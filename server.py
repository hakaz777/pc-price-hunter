import os, time, asyncio, json, re, base64, httpx
from contextlib import asynccontextmanager
from urllib.parse import urlparse
from typing import Optional, List
from pydantic import BaseModel, Field
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, HTMLResponse
from dotenv import load_dotenv

load_dotenv()

WALLET = os.getenv("WALLET_ADDRESS", "").strip()
SERPER_KEY = os.getenv("SERPER_API_KEY", "").strip()
OR_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
ALLOW_DEMO = os.getenv("ALLOW_DEMO", "1").strip() == "1"

H = "https://"
OR_URL = H + "openrouter" + ".ai/api/v1/chat/completions"
SP_URL = H + "google.serper" + ".dev/shopping"
SR_URL = H + "google.serper" + ".dev/search"
FAC_URL = H + "x402" + ".org/facilitator"
G_DOM = "google" + ".com"
USDC_BASE = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
PRICES = {"/api/search": "0.05"}
CACHE_TTL = 600
_CACHE: dict[str, dict] = {}
_HTTP: Optional[httpx.AsyncClient] = None

BAD_HOSTS = ("youtube.", "youtu.be", "reddit.", "wikipedia.", "tomshardware.", "techpowerup.", "notebookcheck.", "pcpartpicker.", "userbenchmark.", "quora.", "forbes.", "ign.", "pcgamer.", "overclockers.", "ixbt.", "habr.")
BAD_WORDS = ("used", "refurbished", "renewed", "open box", "for parts", "б/у", "уценка", "replacement fan", "cooling fan", "waterblock", "gpu bracket", "riser cable", "backplate", "empty box", "box only", "кулер для", "вентилятор для", "водоблок", "кронштейн", "райзер", "коробка от")
CAT_PATHS = ("/p/pl", "/b/", "/c/", "/s?", "/search", "/category", "/collections", "/gp/browse", "/sch/", "/wholesale")
SINGLE_PART_START = ("graphics card ", "video card ", "motherboard ", "power supply ", "case only ", "видеокарта ", "материнская плата ", "блок питания ", "корпус ")

@asynccontextmanager
async def lifespan(app: FastAPI):
    global _HTTP
    _HTTP = httpx.AsyncClient(timeout=10.0, limits=httpx.Limits(max_connections=40, max_keepalive_connections=20))
    try:
        yield
    finally:
        await _HTTP.aclose()

app = FastAPI(title="Autonomous Global Tech & Price Agent x402", version="12.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"], expose_headers=["X-PAYMENT-RESPONSE"])

class SearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=400, description="Hardware query, PC budget, or product model")

class OfferItem(BaseModel):
    store: str
    title: str
    price_raw: str
    price_usd: Optional[float] = None
    total_usd: Optional[float] = None
    shipping: str
    url: str
    tag: Optional[str] = None

class BuildComparison(BaseModel):
    diy_complete: bool
    diy_total_usd: Optional[float] = None
    cheapest_prebuilt_usd: Optional[float] = None
    cheaper_option: Optional[str] = None
    savings_usd: Optional[float] = None

class SearchResponse(BaseModel):
    query: str
    country: str
    answer: str
    comparison: Optional[BuildComparison] = None
    verified_offers: List[OfferItem]
    verified: bool = True

def num_price(val) -> float:
    try:
        m = re.search(r"\d[\d\s.,]*\d|\d", str(val or ""))
        if not m:
            return 0.0
        s = re.sub(r"\s+", "", m.group(0))
        if "," in s and "." in s:
            s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
        elif "," in s:
            s = s.replace(",", ".") if len(s.split(",")[-1]) in (1, 2) else s.replace(",", "")
        elif "." in s and re.fullmatch(r"\d{1,3}(?:\.\d{3})+", s):
            s = s.replace(".", "")
        return float(s or 0)
    except Exception:
        return 0.0

def to_usd(val_raw: str, num: float) -> float:
    t = str(val_raw or "").lower()
    if "₽" in t or "rub" in t or "руб" in t:
        return round(num / 92.0, 2)
    if "₸" in t or "kzt" in t:
        return round(num / 485.0, 2)
    if "€" in t or "eur" in t:
        return round(num * 1.08, 2)
    if "£" in t or "gbp" in t:
        return round(num * 1.27, 2)
    return round(num, 2)

def ship_cost(val) -> float:
    t = str(val or "").lower()
    if not t or "free" in t or "бесплат" in t:
        return 0.0
    m = re.search(r"(?:[\$€£₸₽]\s?\d[\d\s.,]*|\d[\d\s.,]*\s?(?:usd|eur|gbp|kzt|rub|₸|₽|\$|€|£))", t)
    return to_usd(m.group(0), num_price(m.group(0))) if m else 0.0

def is_clean(title: str, url: str, prebuilt_only: bool = False) -> bool:
    tl, ul = title.strip().lower(), url.strip().lower()
    if not ul.startswith("http") or G_DOM in ul:
        return False
    if any(b in ul for b in BAD_HOSTS) or any(cp in ul for cp in CAT_PATHS) or any(w in tl for w in BAD_WORDS):
        return False
    if prebuilt_only and any(tl.startswith(sp) for sp in SINGLE_PART_START):
        return False
    return True

def extract_json_obj(txt: str) -> dict:
    dec = json.JSONDecoder()
    for i, ch in enumerate(txt):
        if ch == "{":
            try:
                obj, _ = dec.raw_decode(txt[i:])
                if isinstance(obj, dict):
                    return obj
            except Exception:
                continue
    am = re.search(r'"answer"\s*:\s*"((?:[^"\\]|\\.)*)"', txt, re.S)
    return {"answer": am.group(1).replace('\\"', '"').replace("\\n", "\n")} if am else {}

async def post_json(url: str, headers: dict, payload: dict):
    if _HTTP is not None:
        return await _HTTP.post(url, headers=headers, json=payload)
    async with httpx.AsyncClient(timeout=10.0) as c:
        return await c.post(url, headers=headers, json=payload)

async def ai_json(prompt: str) -> dict:
    if not OR_KEY:
        return {}
    models = ["google/gemini-2.0-flash-001", "openai/gpt-4o-mini", "deepseek/deepseek-chat-v3-0324", "openrouter/free"]
    hdrs = {"Authorization": f"Bearer {OR_KEY}", "Content-Type": "application/json", "HTTP-Referer": H + "pc-price-hunter.onrender" + ".com", "X-Title": "PC Price Hunter"}
    for m_name in models:
        try:
            r = await post_json(OR_URL, hdrs, {"model": m_name, "messages": [{"role": "user", "content": prompt}], "temperature": 0.1})
            if r.status_code != 200:
                continue
            txt = next(iter(r.json().get("choices", [])), {}).get("message", {}).get("content", "").strip()
            txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()
            parsed = extract_json_obj(txt)
            if parsed:
                return parsed
        except Exception:
            continue
    return {}

def build_requirements(request: Request, price_usd: str) -> dict:
    return {
        "scheme": "exact",
        "network": "base",
        "maxAmountRequired": str(int(float(price_usd) * 1_000_000)),
        "resource": str(request.url),
        "description": f"Global Tech Price, DIY vs Prebuilt Comparator (${price_usd} USDC)",
        "mimeType": "application/json",
        "payTo": WALLET,
        "maxTimeoutSeconds": 60,
        "asset": USDC_BASE,
        "extra": {"name": "USD Coin", "version": "2"}
    }

async def verify_x402(request: Request, price_usd: str) -> tuple[Optional[JSONResponse], dict]:
    if ALLOW_DEMO and request.query_params.get("demo") == "1":
        return None, {}
    if not re.fullmatch(r"0x[a-fA-F0-9]{40}", WALLET):
        return JSONResponse(status_code=500, content={"error": "WALLET_ADDRESS is missing or invalid"}), {}
    req_spec = build_requirements(request, price_usd)
    xpay = (request.headers.get("X-PAYMENT") or "").strip()
    if not xpay:
        return JSONResponse(status_code=402, content={"error": "Payment Required", "x402Version": 1, "accepts": [req_spec]}), {}
    try:
        pay_obj = json.loads(base64.b64decode(xpay).decode("utf-8"))
        vr = await post_json(FAC_URL + "/verify", {"Content-Type": "application/json"}, {"x402Version": 1, "paymentPayload": pay_obj, "paymentRequirements": req_spec})
        vdata = vr.json() if vr.status_code == 200 else {}
        if not vdata.get("isValid"):
            return JSONResponse(status_code=402, content={"error": vdata.get("invalidReason") or "Invalid x402 payment", "x402Version": 1, "accepts": [req_spec]}), {}
        sr = await post_json(FAC_URL + "/settle", {"Content-Type": "application/json"}, {"x402Version": 1, "paymentPayload": pay_obj, "paymentRequirements": req_spec})
        sdata = sr.json() if sr.status_code == 200 else {"success": True, "network": "base"}
        hdr = {"X-PAYMENT-RESPONSE": base64.b64encode(json.dumps(sdata).encode("utf-8")).decode("utf-8")}
        return None, hdr
    except Exception:
        return JSONResponse(status_code=402, content={"error": "Malformed X-PAYMENT header", "x402Version": 1, "accepts": [req_spec]}), {}

@app.get("/", response_class=HTMLResponse)
async def home():
    html = """<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Global Tech & Price Agent x402</title><style>
body{background:#0d1117;color:#e6edf3;font-family:system-ui,sans-serif;max-width:780px;margin:0 auto;padding:24px}
h1{font-size:21px;color:#58a6ff;margin:0 0 6px}.sub{font-size:13px;color:#8b949e;margin-bottom:18px}
.bar{display:flex;gap:10px;margin-bottom:18px}input{flex:1;padding:12px;border-radius:8px;border:1px solid #30363d;background:#161b22;color:#fff;font-size:15px}
button{padding:12px 18px;border-radius:8px;border:none;background:#238636;color:#fff;font-weight:600;cursor:pointer}
.box{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:16px;margin-bottom:12px;line-height:1.5}
.price{font-size:19px;font-weight:700;color:#3fb950;margin:6px 0}a{color:#58a6ff;text-decoration:none;font-size:14px}
.ship{font-size:12px;color:#d2a8ff;margin-bottom:6px}.meta{font-size:12px;color:#8b949e;margin-top:16px}</style></head><body>
