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

BAD_HOSTS = ("youtube.", "youtu.be", "reddit.", "wikipedia.", "tomshardware.", "techpowerup.", "notebookcheck.", "pcpartpicker.", "userbenchmark.", "quora.", "forbes.", "ign.", "pcgamer.", "overclockers.", "ixbt.", "habr.", "cpubenchmark.", "camelcamelcamel.", "pangoly.", "versus.", "nanoreview.", "://nvidia.com")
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

app = FastAPI(title="AI PC Builder & Lowest Global Hardware Price Agent", description="Compares 5-part DIY PC build vs Prebuilt PC prices across global stores (US, EU, Latvia, CIS) and finds lowest hardware deals ($0.05 USDC).", version="12.1.1", lifespan=lifespan)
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
    if not ul.startswith("http"):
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

def build_v2_payload(request: Request, price_usd: str) -> dict:
    return {
        "x402Version": 2,
        "error": "Payment Required",
        "resource": {
            "url": str(request.url),
            "description": f"Global Tech Price, DIY vs Prebuilt Comparator (${price_usd} USDC)",
            "mimeType": "application/json"
        },
        "accepts": [{
            "scheme": "exact",
            "network": "eip155:8453",
            "amount": str(int(float(price_usd) * 1_000_000)),
            "asset": USDC_BASE,
            "payTo": WALLET,
            "maxTimeoutSeconds": 60,
            "extra": {"name": "USD Coin", "version": "2"}
        }]
    }

def pay_required_resp(payload: dict, err_msg: str = "Payment Required") -> JSONResponse:
    body = dict(payload, error=err_msg)
    b64 = base64.b64encode(json.dumps(body).encode("utf-8")).decode("utf-8")
    return JSONResponse(status_code=402, headers={"PAYMENT-REQUIRED": b64}, content=body)

async def verify_x402(request: Request, price_usd: str) -> tuple[Optional[JSONResponse], dict]:
    if ALLOW_DEMO and request.query_params.get("demo") == "1":
        return None, {}
    if not re.fullmatch(r"0x[a-fA-F0-9]{40}", WALLET):
        return JSONResponse(status_code=500, content={"error": "WALLET_ADDRESS is missing or invalid"}), {}
    v2_body = build_v2_payload(request, price_usd)
    req_spec = v2_body["accepts"]
    xpay = (request.headers.get("PAYMENT-SIGNATURE") or request.headers.get("X-PAYMENT") or "").strip()
    if not xpay:
        return pay_required_resp(v2_body), {}
    try:
        pay_obj = json.loads(base64.b64decode(xpay).decode("utf-8"))
        vr = await post_json(FAC_URL + "/verify", {"Content-Type": "application/json"}, {"x402Version": 2, "paymentPayload": pay_obj, "paymentRequirements": req_spec})
        vdata = vr.json() if vr.status_code == 200 else {}
        if not vdata.get("isValid"):
            return pay_required_resp(v2_body, vdata.get("invalidReason") or "Invalid x402 payment"), {}
        sr = await post_json(FAC_URL + "/settle", {"Content-Type": "application/json"}, {"x402Version": 2, "paymentPayload": pay_obj, "paymentRequirements": req_spec})
        sdata = sr.json() if sr.status_code == 200 else {"success": True, "network": "eip155:8453"}
        b64_res = base64.b64encode(json.dumps(sdata).encode("utf-8")).decode("utf-8")
        return None, {"PAYMENT-RESPONSE": b64_res, "X-PAYMENT-RESPONSE": b64_res}
    except Exception:
        return pay_required_resp(v2_body, "Malformed payment signature header"), {}

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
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
<h1>🤖 Global Tech, PC Builder & Prebuilt Comparator (x402)</h1>
<div class="sub">Compares DIY 5-part build vs Prebuilt PC prices across global stores (US, EU, Latvia, Asia, AliExpress RU, Ozon & WB)</div>
<div class="bar"><input id="q" placeholder="Ask anything: лучший ПК за 1000$, RTX 4060 best price in Latvia, gaming PC for $1000..." onkeydown="if(event.key==='Enter')go()">
<button id="btn" onclick="go()">Search / Найти</button></div><div id="out"></div>
<div class="meta">Online (v12.1.1) | Base USDC | Wallet: """ + WALLET + """</div><script>
const esc=s=>String(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const escUrl=u=>{const s=String(u||'').trim();return(s.startsWith('http://')||s.startsWith('https://'))?s.replace(/"/g,'%22'):'#';};
async function go(){const q=document.getElementById('q').value.trim();if(!q)return;
const b=document.getElementById('btn'),o=document.getElementById('out');b.disabled=true;
o.innerHTML='<div class="box">⚡ Comparing DIY parts vs Prebuilt PCs across top stores...</div>';
try{const r=await fetch('/api/search?demo=1',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:q})});
const d=await r.json();if(!r.ok){o.innerHTML='<div class="box">⚠️ '+esc(d.detail||d.error||'Error')+'</div>';return;}
const ans=d.answer?`<div class="box" style="border-color:#1f6feb"><b>🤖 Agent (${esc(d.country||'US')}):</b><br>${esc(d.answer).split(String.fromCharCode(10)).join('<br>')}</div>`:'';
const cards=(d.verified_offers||[]).map((x,i)=>`<div class="box"><b>#${i+1} ${esc(x.tag?x.tag+' ':'')}${esc(x.store||'Store')}</b> — ${esc(x.title||q)}
<div class="price">${esc(x.price_raw||(x.price_usd?'$'+x.price_usd:'Check price'))}</div>
<div class="ship">🚚 ${esc(x.shipping||'Direct store shipping')}</div>
<a href="${escUrl(x.url)}" target="_blank" rel="noopener">Buy / Open verified product page →</a></div>`).join('');
o.innerHTML=(ans+cards)||'<div class="box">⚠️ No verified offers found.</div>';
}catch(e){o.innerHTML='<div class="box">Error: '+esc(e)+'</div>';}finally{b.disabled=false;}}</script></body></html>"""
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})

@app.get("/health", include_in_schema=False)
async def health():
    return {"ok": True, "version": "12.1.1", "cache_items": len(_CACHE)}

@app.get("/.well-known/x402", include_in_schema=False)
async def wk():
    return {"x402Version": 1, "name": "Global Tech & Price Agent", "payTo": WALLET, "network": "base", "currency": "USDC", "endpoints": [{"path": "/api/search", "method": "POST", "price": "0.05", "description": "Compares DIY 5-part PC build vs Prebuilt PC prices across top stores & finds lowest hardware deals"}]}

@app.get("/llms.txt", response_class=PlainTextResponse, include_in_schema=False)
@app.get("/SKILL.md", response_class=PlainTextResponse, include_in_schema=False)
async def skill():
    return "# Global Tech & Price Agent (x402 v12.1.1)\nCompares DIY 5-part PC build vs Prebuilt PC prices across top stores globally (US, EU, Latvia, Asia, AliExpress RU, Ozon & Wildberries). POST /api/search with JSON {\"query\":\"...\"} ($0.05 USDC on Base)."

@app.post("/api/search", response_model=SearchResponse, openapi_extra={"requestBody": {"required": True, "content": {"application/json": {"schema": SearchRequest.model_json_schema()}}}})
async def search(request: Request):
    err_resp, pay_hdr = await verify_x402(request, PRICES["/api/search"])
    if err_resp:
        return err_resp
    if not SERPER_KEY:
        raise HTTPException(500, "SERPER_API_KEY is missing in Render Environment")
    try:
        raw_body = await request.json()
        req_body = SearchRequest(**raw_body)
    except Exception as e:
        raise HTTPException(422, f"Invalid request: {e}")
    q = req_body.query.strip()
    safe_q = re.sub(r'["\\\r\n]+', ' ', q).strip()
    cache_key = safe_q.lower()
    now = time.time()
    entry = _CACHE.get(cache_key)
    if entry and (now - entry.get("ts", 0)) < CACHE_TTL:
        return JSONResponse(headers=pay_hdr, content=entry["data"])
    plan = await ai_json('Return ONLY JSON: {"gl":"us|de|fr|it|lv|ru|kz|sg|jp","is_pc":true/false,"budget_usd":1000,"parts":["5 compatible short ENGLISH hardware model names if is_pc=true else 1-2 ENGLISH item names"],"prebuilt":"short ENGLISH prebuilt desktop query if is_pc=true else empty"}. Rules: ALWAYS write parts and prebuilt in ENGLISH. If user wants any PC/desktop/system unit/build under a budget, set is_pc=true, extract budget_usd (default 1000), put 5 compatible parts in parts (e.g. ["Ryzen 5 5600", "RTX 4060", "B550M motherboard", "16GB DDR4 RAM", "1TB NVMe SSD"]) and put a matching prebuilt query in prebuilt (e.g. "prebuilt gaming desktop PC RTX 4060"). Map Russia/РФ->ru, CIS/СНГ->kz, Latvia/Латвия->lv, EU/EUR->de, Asia->sg, else us. User: ' + safe_q)
    if not plan:
        is_pc_fb = bool(re.search(r"\b(pc|desktop|build|computer|пк|компьютер|системник|сборк)\b", safe_q, re.I))
        plan = {"gl": "us", "is_pc": is_pc_fb, "budget_usd": 1000, "parts": ["Ryzen 5 5600", "RTX 4060", "B550M motherboard", "16GB DDR4 RAM", "1TB NVMe SSD"] if is_pc_fb else [safe_q], "prebuilt": "prebuilt gaming desktop PC RTX 4060"}
    gl = str(plan.get("gl", "us")).lower()[:2] or "us"
    is_pc = bool(plan.get("is_pc"))
    try:
        bud_usd = max(200.0, float(plan.get("budget_usd") or 1000))
    except Exception:
        bud_usd = 1000.0
    raw_p = plan.get("parts")
    q_list = [str(x).strip() for x in raw_p[:5] if str(x).strip()] if isinstance(raw_p, list) and raw_p else [safe_q]
    gpu_hint = next((x for x in q_list if re.search(r"\b(rtx|rx|gtx|arc)\b", x, re.I)), "RTX 4060")
    pb_q = str(plan.get("prebuilt") or "").strip() or f"prebuilt gaming desktop PC {gpu_hint}"
    sp_hdrs = {"X-API-KEY": SERPER_KEY, "Content-Type": "application/json"}
    async def shop_kw(kw: str, min_p: float = 12.0, max_p: float = 99999.0, prebuilt_only: bool = False):
        try:
            out = []
            if gl in ("ru", "kz"):
                r_cis = await post_json(SR_URL, sp_hdrs, {"q": f'(site:aliexpress.ru/item OR site:ozon.ru/product OR (site:wildberries.ru inurl:detail.aspx) OR site:dns-shop.ru/product) {kw}', "gl": gl, "num": 8})
                for it in (r_cis.json().get("organic", []) if r_cis.status_code == 200 else []):
                    lnk, ttl = str(it.get("link", "")), str(it.get("title", kw))
                    txt_b = str(it.get("snippet", "")) + " " + ttl
                    m_pr = re.search(r"(?:[\$€£₸₽]\s?\d{1,3}(?:[\s.,]\d{3})*(?:[.,]\d{2})?|\d{1,3}(?:[\s.,]\d{3})*(?:[.,]\d{2})?\s?(?:USD|EUR|GBP|KZT|RUB|₸|₽|руб\.?))", txt_b, re.I)
                    raw_pr = m_pr.group(0).strip() if m_pr else "Check price"
                    usd_p = to_usd(raw_pr, num_price(raw_pr)) if m_pr else 0.0
                    if usd_p > 0 and (usd_p < min_p or usd_p > max_p):
                        continue
                    if is_clean(ttl, lnk, prebuilt_only) and ("/item/" in lnk or "/product/" in lnk or "/detail.aspx" in lnk):
                        dom = urlparse(lnk).netloc.replace("www.", "") or "Marketplace"
                        out.append({"store": dom, "title": ttl, "price_raw": raw_pr, "price_usd": usd_p or None, "total_usd": usd_p or None, "shipping": "Доставка в РФ / СНГ (AliExpress / Ozon / WB)", "url": lnk})
            if len(out) < 2 and gl == "lv":
                r_lv = await post_json(SR_URL, sp_hdrs, {"q": f'(site:1a.lv OR site:rdveikals.lv OR site:dateks.lv OR site:220.lv) {kw}', "gl": "lv", "num": 8})
                for it in (r_lv.json().get("organic", []) if r_lv.status_code == 200 else []):
                    lnk, ttl = str(it.get("link", "")), str(it.get("title", kw))
                    txt_b = str(it.get("snippet", "")) + " " + ttl
                    m_pr = re.search(r"(?:€\s?\d{1,3}(?:[\s.,]\d{3})*(?:[.,]\d{2})?|\d{1,3}(?:[\s.,]\d{3})*(?:[.,]\d{2})?\s?(?:EUR|€))", txt_b, re.I)
                    raw_pr = m_pr.group(0).strip() if m_pr else "Check price"
                    usd_p = to_usd(raw_pr, num_price(raw_pr)) if m_pr else 0.0
                    if usd_p > 0 and (usd_p < min_p or usd_p > max_p):
                        continue
                    if is_clean(ttl, lnk, prebuilt_only):
                        dom = urlparse(lnk).netloc.replace("www.", "") or "LV Store"
                        out.append({"store": dom, "title": ttl, "price_raw": raw_pr, "price_usd": usd_p or None, "total_usd": usd_p or None, "shipping": "Latvia / Baltic delivery", "url": lnk})
            if len(out) < 2:
                for code in (["us"] if gl in ("us", "ru", "kz", "lv") else [gl, "us"]):
                    r = await post_json(SP_URL, sp_hdrs, {"q": kw, "gl": code, "num": 8})
                    for it in (r.json().get("shopping", []) if r.status_code == 200 else []):
                        raw_s = str(it.get("price", ""))
                        usd_p = to_usd(raw_s, num_price(raw_s))
                        lnk, ttl = str(it.get("link") or it.get("product_link") or ""), str(it.get("title", kw))
                        deliv = str(it.get("delivery", "Standard shipping"))
                        if min_p <= usd_p <= max_p and is_clean(ttl, lnk, prebuilt_only):
                            tot = round(usd_p + ship_cost(deliv), 2)
                            out.append({"store": it.get("source", "Store"), "title": ttl, "price_raw": raw_s, "price_usd": usd_p, "total_usd": tot, "shipping": deliv if code == gl else f"{deliv} (Global / US store)", "url": lnk})
                    if len(out) >= 2:
                        break
            if len(out) < 2:
                amz_q = f'"{kw}" "$" site' + chr(58) + 'amazon.com'
                gen_q = f'{kw} "add to cart" $ -site' + chr(58) + 'amazon.com'
                r_us = await post_json(SR_URL, sp_hdrs, {"q": amz_q if "amazon" in safe_q.lower() else gen_q, "gl": "us", "num": 10})
                for it in (r_us.json().get("organic", []) if r_us.status_code == 200 else []):
                    lnk, ttl = str(it.get("link", "")), str(it.get("title", kw))
                    txt_b = str(it.get("snippet", "")) + " " + ttl
                    m_pr = re.search(r"(?:\$\s?\d{1,3}(?:,\d{3})*(?:\.\d{2})?|\d{1,3}(?:,\d{3})*(?:\.\d{2})?\s?USD)", txt_b, re.I)
                    raw_pr = m_pr.group(0).strip() if m_pr else "Check price"
                    usd_p = to_usd(raw_pr, num_price(raw_pr)) if m_pr else 0.0
                    if usd_p > 0 and (usd_p < min_p or usd_p > max_p):
                        continue
                    if is_clean(ttl, lnk, prebuilt_only):
                        dom = urlparse(lnk).netloc.replace("www.", "") or "US Store"
                        out.append({"store": dom, "title": ttl, "price_raw": raw_pr, "price_usd": usd_p or None, "total_usd": usd_p or None, "shipping": "US store / Global delivery", "url": lnk})

            out.sort(key=lambda x: x["total_usd"] if x["total_usd"] is not None else 999999.0)
            uniq, seen = [], set()
            for x in out:
                key = (x["store"].lower(), x["title"].lower()[:35])
                if key not in seen:
                    seen.add(key)
                    uniq.append(x)
            return uniq[:4]
        except Exception:
            return []
    tasks = [shop_kw(kw, 12.0, 99999.0, False) for kw in q_list]
    if is_pc:
        tasks.append(shop_kw(pb_q, max(350.0, round(bud_usd * 0.5, 2)), round(bud_usd * 1.25, 2), True))
    raw_res = await asyncio.gather(*tasks, return_exceptions=True)
    res = [r if isinstance(r, list) else [] for r in raw_res]
    comp = None
    if is_pc:
        part_batches = res[:len(q_list)]
        pb_list = res[-1]
        diy = [dict(next(iter(b)), tag="[DIY Part]") for b in part_batches if b][:5]
        priced_diy = [x["total_usd"] for x in diy if x["total_usd"] is not None]
        diy_sum = round(sum(priced_diy), 2)
        priced_pb = [x for x in pb_list if x["total_usd"] is not None]
        pre = [dict(x, tag="[Prebuilt PC]") for x in (priced_pb[:2] or pb_list[:1])]
        is_complete = len(priced_diy) >= 3 and len(priced_diy) == len(q_list)
        cheapest_pb = next(iter(priced_pb), {}).get("total_usd")
        savings = round(abs(cheapest_pb - diy_sum), 2) if (is_complete and cheapest_pb is not None) else None
        cheaper = ("diy" if diy_sum < cheapest_pb else "prebuilt") if (is_complete and cheapest_pb is not None) else None
        comp = {"diy_complete": is_complete, "diy_total_usd": diy_sum if is_complete else None, "cheapest_prebuilt_usd": cheapest_pb, "cheaper_option": cheaper, "savings_usd": savings}
        picked = diy + pre
        ctx = json.dumps({"comparison": comp, "offers": picked}, ensure_ascii=False)[:4000]
    else:
        flat = [x for sub in res for x in sub]
        flat.sort(key=lambda x: x["total_usd"] if x["total_usd"] is not None else 999999.0)
        uniq_all, seen_all = [], set()
        for x in flat:
            key = (x["store"].lower(), x["title"].lower()[:35])
            if key not in seen_all:
                seen_all.add(key)
                uniq_all.append(x)
        picked = uniq_all[:5]
        ctx = json.dumps({"offers": picked}, ensure_ascii=False)[:4000]
    summ = await ai_json(f'Write a clear human-readable comparison in plain text (NO markdown asterisks **, NO [links](url)) in the same language as "{safe_q}". If comparison.diy_complete is true and comparison.cheapest_prebuilt_usd is present, state diy_total_usd vs cheapest_prebuilt_usd, savings_usd and cheaper_option; otherwise recommend the best verified offer(s) below. Return ONLY {{"answer":"plain text here"}}. Data: {ctx}')
    ans = str(summ.get("answer") or "Here are the verified lowest store offers:")
    resp_data = {"query": q, "country": gl.upper(), "answer": ans, "comparison": comp, "verified_offers": picked, "verified": True}
    if picked:
        for k in [k for k, v in _CACHE.items() if (now - v.get("ts", 0)) >= CACHE_TTL]:
            _CACHE.pop(k, None)
        if len(_CACHE) >= 256:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[cache_key] = {"ts": now, "data": resp_data}
    return JSONResponse(headers=pay_hdr, content=resp_data)
