import os, asyncio, json, re, httpx
from urllib.parse import urlparse
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse, HTMLResponse
from dotenv import load_dotenv

load_dotenv()
app = FastAPI(title="Autonomous Global Tech & Price Agent x402", version="6.2.0")

WALLET = os.getenv("WALLET_ADDRESS", "").strip()
SERPER_KEY = os.getenv("SERPER_API_KEY", "").strip()
OR_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
H = "https://"
OR_URL = H + "openrouter" + ".ai/api/v1/chat/completions"
SP_URL = H + "google.serper" + ".dev/shopping"
SR_URL = H + "google.serper" + ".dev/search"
G_DOM = "google" + ".com"
PRICES = {"/api/search": "0.05"}

BAD_HOSTS = ("youtube.", "youtu.be", "reddit.", "wikipedia.", "tomshardware.", "techpowerup.", "notebookcheck.", "pcpartpicker.", "userbenchmark.", "quora.", "forbes.", "ign.", "pcgamer.", "overclockers.", "ixbt.", "habr.", "dns-club.")
USED_WORDS = ("used", "refurbished", "renewed", "pre-owned", "open box", "for parts", "б/у", "уценка", "восстановлен")
ACC_WORDS = ("replacement fan", "cooling fan", "waterblock", "water block", "gpu bracket", "support bracket", "riser cable", "power cable", "adapter cable", "backplate", "heatsink", "shroud", "empty box", "box only", "кулер для", "вентилятор для", "водоблок", "кронштейн", "держатель для", "райзер", "кабель питания", "переходник", "коробка от")
CAT_PATHS = ("/p/pl", "/b/", "/c/", "/s?", "/search", "/category", "/collections", "/gp/browse", "/sch/", "/wholesale")
STRICT_TAGS = ("ti", "super", "xt", "xtx", "16gb", "12gb", "24gb", "pro", "max", "ultra", "x3d")

def num_price(val) -> float:
    try:
        s = re.sub(r"[^\d.,]", "", str(val))
        if "," in s and "." in s:
            s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
        elif "," in s:
            s = s.replace(",", ".") if len(s.split(",")[-1]) == 2 else s.replace(",", "")
        return float(s or 0)
    except Exception:
        return 0.0

def ship_cost(val) -> float:
    t = str(val or "").lower()
    if not t or "free" in t or "бесплат" in t:
        return 0.0
    m = re.search(r"(?:[\$€£₸₽]\s?[\d.,]+|[\d.,]+\s?(?:usd|eur|kzt|rub|₸|₽|\$|€))", t)
    return num_price(m.group(0)) if m else 0.0

def matches_exact_model(kw: str, title: str) -> bool:
    kl = re.sub(r"[^a-z0-9\s]", " ", kw.lower()).split()
    tl = " " + re.sub(r"[^a-z0-9\s]", " ", title.lower()) + " "
    for tag in STRICT_TAGS:
        if tag in kl and f" {tag} " not in tl:
            return False
    nums = [w for w in kl if w.isdigit() and len(w) >= 3]
    for n in nums:
        if f" {n} " not in tl:
            return False
    return True

def is_clean_item(title: str, url: str) -> bool:
    tl = title.lower()
    ul = url.lower()
    if not ul.startswith("http") or G_DOM in ul:
        return False
    if any(b in ul for b in BAD_HOSTS) or any(cp in ul for cp in CAT_PATHS):
        return False
    if any(u in tl for u in USED_WORDS) or any(a in tl for a in ACC_WORDS):
        return False
    return True

async def req(method: str, url: str, **kw):
    async with httpx.AsyncClient(timeout=18.0) as c:
        return await c.request(method, url, **kw)

async def ai_json(prompt: str) -> dict:
    models = ["deepseek/deepseek-v4-flash", "deepseek/deepseek-v4.1-flash", "mistralai/mistral-small-3.1-24b-instruct:free", "openrouter/free"]
    hdrs = {"Authorization": f"Bearer {OR_KEY}", "Content-Type": "application/json", "HTTP-Referer": H + "pc-price-hunter.onrender" + ".com", "X-Title": "PC Price Hunter"}
    last_err = ""
    for m_name in models:
        try:
            payload = {"model": m_name, "messages": [{"role": "user", "content": prompt}], "temperature": 0.1}
            if "deepseek" in m_name:
                payload["reasoning"] = {"effort": "none"}
            r = await req("POST", OR_URL, headers=hdrs, json=payload)
            if r.status_code != 200:
                last_err = f"{m_name}: HTTP {r.status_code}"
                continue
            txt = next(iter(r.json().get("choices", [])), {}).get("message", {}).get("content", "").strip()
            txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()
            m = re.search(r"\{.*\}", txt, re.S)
            if m:
                raw_j = re.sub(r"[\x00-\x1f]+", " ", m.group(0))
                try:
                    return json.loads(raw_j)
                except Exception:
                    am = re.search(r'"answer"\s*:\s*"(.*)"\s*\}', raw_j, re.S)
                    if am:
                        return {"answer": am.group(1).replace('\\"', '"')}
        except Exception as e:
            last_err = str(e)
    raise RuntimeError(f"AI notice ({last_err})")

def x402_gate(request: Request, price_usd: str):
    pay = request.headers.get("X-PAYMENT") or request.headers.get("Authorization")
    if not pay and request.query_params.get("demo") != "1":
        if not WALLET:
            return JSONResponse(status_code=500, content={"error": "WALLET_ADDRESS is not configured"})
        return JSONResponse(status_code=402, headers={"Access-Control-Expose-Headers": "X-PAYMENT-RESPONSE"}, content={"error": "Payment Required", "x402Version": 1, "accepts": [{"scheme": "exact", "network": "base", "maxAmountRequired": str(int(float(price_usd)*1_000_000)), "resource": str(request.url), "description": f"Global Direct Store Price & PC Builder Agent (${price_usd} USDC)", "mimeType": "application/json", "payTo": WALLET, "maxTimeoutSeconds": 60, "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", "extra": {"name": "USD Coin", "version": "2"}}]})
    return None

@app.get("/", response_class=HTMLResponse)
async def home():
    return """<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Global Tech & Price Agent x402</title><style>
body{background:#0d1117;color:#e6edf3;font-family:system-ui,sans-serif;max-width:780px;margin:0 auto;padding:24px}
h1{font-size:21px;color:#58a6ff;margin:0 0 6px}.sub{font-size:13px;color:#8b949e;margin-bottom:18px}
.bar{display:flex;gap:10px;margin-bottom:18px}input{flex:1;padding:12px;border-radius:8px;border:1px solid #30363d;background:#161b22;color:#fff;font-size:15px}
button{padding:12px 18px;border-radius:8px;border:none;background:#238636;color:#fff;font-weight:600;cursor:pointer}
.box{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:16px;margin-bottom:12px;line-height:1.5}
.price{font-size:19px;font-weight:700;color:#3fb950;margin:6px 0}a{color:#58a6ff;text-decoration:none;font-size:14px}
.ship{font-size:12px;color:#d2a8ff;margin-bottom:6px}.meta{font-size:12px;color:#8b949e;margin-top:16px}</style></head><body>
<h1>🤖 Global Tech, PC Builder & Shipping Agent (x402)</h1>
<div class="sub">Cross-store price comparison (US, EU, Asia, AliExpress RU, Ozon & Wildberries), exact model match & total cost</div>
<div class="bar"><input id="q" placeholder="Ask anything: RTX 4060 Ti 16GB best price in USA, собери ПК за 1000$ с доставкой в РФ..." onkeydown="if(event.key==='Enter')go()">
<button id="btn" onclick="go()">Search / Найти</button></div><div id="out"></div>
<div class="meta">Online (v6.2.0) | Base USDC | Wallet: """ + WALLET + """</div><script>
async function go(){const q=document.getElementById('q').value.trim();if(!q)return;
const b=document.getElementById('btn'),o=document.getElementById('out');b.disabled=true;
o.innerHTML='<div class="box">⚡ Comparing top stores, filtering exact models & calculating item + shipping...</div>';
try{const r=await fetch('/api/search?demo=1',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:q})});
const d=await r.json();if(!r.ok){o.innerHTML='<div class="box">⚠️ '+(d.detail||'Error')+'</div>';return;}
const ans=d.answer?`<div class="box" style="border-color:#1f6feb"><b>🤖 Agent (${d.country||'US'}):</b><br>${d.answer.replace(/\\n/g,'<br>')}</div>`:'';
const cards=(d.verified_offers||[]).map((x,i)=>`<div class="box"><b>#${i+1} ${x.store||'Store'}</b> — ${x.title||q}
<div class="price">${x.price_raw||('$'+x.price_num)}</div>
<div class="ship">🚚 ${x.shipping||'Direct store shipping'}</div>
<a href="${x.url}" target="_blank">Buy / Open verified product page →</a></div>`).join('');
o.innerHTML=(ans+cards)||'<div class="box">⚠️ No verified exact-match NEW offers found.</div>';
}catch(e){o.innerHTML='<div class="box">Error: '+e+'</div>';}finally{b.disabled=false;}}</script></body></html>"""

@app.get("/health")
async def health(): return {"ok": True}

@app.get("/.well-known/x402")
async def wk():
    return {"x402Version": 1, "name": "Global Tech & Price Agent", "payTo": WALLET, "network": "base", "currency": "USDC", "endpoints": [{"path": "/api/search", "method": "POST", "price": "0.05", "description": "Cross-store lowest NEW price comparison (item + shipping), exact model verification & compatible PC builder"}]}

@app.get("/llms.txt", response_class=PlainTextResponse)
@app.get("/SKILL.md", response_class=PlainTextResponse)
async def skill():
    return "# Global Tech & Price Agent (x402)\nCompares top stores globally (US, EU, Asia, AliExpress RU, Ozon & Wildberries), verifies exact models (no fans/used/wrong tier), sums item + shipping & builds compatible PCs. POST /api/search ($0.05 USDC on Base)."

@app.post("/api/search")
async def search(request: Request):
    p = x402_gate(request, PRICES["/api/search"])
    if p: return p
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid JSON")
    q = str(body.get("query", "")).strip()
    if not q: raise HTTPException(400, "Empty query")
    if not SERPER_KEY: raise HTTPException(500, "SERPER_API_KEY is missing in Render Environment")
    safe_q = q.replace('"', "'")
    try:
        plan = await ai_json('Analyze this hardware request and return ONLY JSON: {"gl":"2-letter Google country code like us, de, fr, it, lv, ru, kz, sg, jp","queries":["1 to 5 exact English product models"],"min_usd":25,"is_build":true/false}. Rules: set min_usd to ~40% of realistic lowest market price for the cheapest queried item so fans/cables are rejected (e.g. RTX 4060->180, RAM->25). If is_build=true, CPU and Motherboard MUST share exact socket & DDR type and list 5 separate parts: [CPU, GPU, Motherboard, RAM, 1TB NVMe SSD]. Map Russia/РФ/Ozon/Wildberries/WB/AliExpress RU->ru, CIS/СНГ->kz, Latvia->lv, Germany/EU/EUR->de, France->fr, Italy->it, Asia->sg, else us. User: ' + safe_q)
    except Exception:
        plan = {"gl": "us", "queries": [safe_q], "min_usd": 20, "is_build": False}
    gl = str(plan.get("gl", "us")).lower()[:2] or "us"
    try:
        min_floor = max(15.0, float(plan.get("min_usd", 20) or 20))
    except Exception:
        min_floor = 20.0
    async def shop_kw(kw: str):
        try:
            out = []
            if gl in ("ru", "kz"):
                r_cis = await req("POST", SR_URL, headers={"X-API-KEY": SERPER_KEY, "Content-Type": "application/json"}, json={"q": f'(site:aliexpress.ru/item OR site:ozon.ru/product OR site:wildberries.ru/catalog OR site:dns-shop.ru/product) {kw}', "gl": gl, "num": 10})
                for it in (r_cis.json().get("organic", []) if r_cis.status_code == 200 else []):
                    lnk = str(it.get("link", ""))
                    ttl = str(it.get("title", kw))
                    txt_blob = str(it.get("snippet", "")) + " " + ttl
                    m_pr = re.search(r"(?:[\$€₸₽]\s?\d[\d\s.,]{1,12}|\d[\d\s.,]{1,12}\s?(?:USD|EUR|KZT|RUB|₸|₽|руб\.?))", txt_blob, re.I)
                    raw_p = m_pr.group(0).strip() if m_pr else "Check price on store"
                    pr = num_price(raw_p)
                    is_item_url = ("/item/" in lnk or "/product/" in lnk or "/detail.aspx" in lnk)
                    if is_clean_item(ttl, lnk) and is_item_url and matches_exact_model(kw, ttl):
                        dom = urlparse(lnk).netloc.replace("www.", "") or "Marketplace"
                        out.append({"store": dom, "title": ttl, "price_raw": raw_p, "price_num": pr or 999999, "total_num": pr or 999999, "shipping": "Доставка в РФ / СНГ (AliExpress / Ozon / WB)", "url": lnk})
            if len(out) < 2:
                codes = ["us"] if gl in ("us", "ru", "kz") else [gl, "us"]
                for code in codes:
                    r = await req("POST", SP_URL, headers={"X-API-KEY": SERPER_KEY, "Content-Type": "application/json"}, json={"q": f"{kw} new", "gl": code, "num": 10})
                    for it in (r.json().get("shopping", []) if r.status_code == 200 else []):
                        pr = num_price(it.get("price", 0))
                        lnk = str(it.get("link", ""))
                        ttl = str(it.get("title", kw))
                        deliv = str(it.get("delivery", "Standard shipping"))
                        if pr >= min_floor and is_clean_item(ttl, lnk) and matches_exact_model(kw, ttl):
                            tot = round(pr + ship_cost(deliv), 2)
                            note = deliv if code == gl else f"{deliv} (Global / US store)"
                            out.append({"store": it.get("source", "Store"), "title": ttl, "price_raw": it.get("price", ""), "price_num": pr, "total_num": tot, "shipping": note, "url": lnk})
                    if len(out) >= 2:
                        break
            out.sort(key=lambda x: x["total_num"])
            uniq, seen = [], set()
            for x in out:
                st = x["store"].lower()
                if st not in seen:
                    seen.add(st)
                    uniq.append(x)
            return uniq[:4]
        except Exception:
            return []
    raw_qs = plan.get("queries")
    q_list = [str(x) for x in raw_qs[:5]] if isinstance(raw_qs, list) and raw_qs else [safe_q]
    batches = await asyncio.gather(*(shop_kw(kw) for kw in q_list))
    flat = [x for sub in batches for x in sub]
    if not plan.get("is_build"):
        flat.sort(key=lambda x: x["total_num"])
        uniq_all, seen_all = [], set()
        for x in flat:
            st = x["store"].lower()
            if st not in seen_all:
                seen_all.add(st)
                uniq_all.append(x)
        picked = uniq_all[:5]
    else:
        picked = [next(iter(sub)) for sub in batches if sub][:6]
    try:
        summ = await ai_json(f'You are a strict hardware & shopping advisor for: {safe_q}. Write a clear, concise summary in "answer" STRICTLY IN THE SAME LANGUAGE as: {safe_q}. Highlight the #1 cheapest verified NEW offer across stores (item + shipping), and if is_build=true verify socket/DDR compatibility and state the exact total sum. Return ONLY JSON: {{"answer":"..."}}. Offers: {json.dumps(picked, ensure_ascii=False)[:4500]}')
        ans = summ.get("answer", "")
    except Exception:
        ans = "Found verified NEW cross-store offers sorted by lowest total price (item + shipping):"
    return {"query": q, "country": gl.upper(), "answer": ans, "verified_offers": picked, "verified": True}
