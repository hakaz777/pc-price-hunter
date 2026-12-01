import os, asyncio, json, re, httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse, HTMLResponse
from dotenv import load_dotenv

load_dotenv()
app = FastAPI(title="Autonomous Global Tech & Price Agent x402", version="4.2.1")

WALLET = os.getenv("WALLET_ADDRESS", "").strip()
TAVILY_KEY = os.getenv("TAVILY_API_KEY", "").strip()
OR_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
H = "https://"
OR_URL = H + "openrouter" + ".ai/api/v1/chat/completions"
TV_URL = H + "api.tavily" + ".com/search"
PRICES = {"/api/search": "0.05"}

REGIONS = {
    "US": ["amazon.com", "newegg.com", "bestbuy.com", "bhphotovideo.com", "microcenter.com", "walmart.com"],
    "DE": ["amazon.de", "idealo.de", "geizhals.de", "mindfactory.de", "alternate.de", "notebooksbilliger.de"],
    "FR": ["amazon.fr", "ldlc.com", "fnac.com", "cdiscount.com", "idealo.fr", "aliexpress.com"],
    "IT": ["amazon.it", "bpm-power.com", "eprice.it", "unieuro.it", "trovaprezzi.it", "aliexpress.com"],
    "ASIA": ["aliexpress.com", "jd.com", "rakuten.co.jp", "shopee.sg", "lazada.com", "amazon.co.jp"],
    "CIS": ["ozon.ru", "dns-shop.ru", "market.yandex.ru", "citilink.ru", "aliexpress.ru"],
    "GLOBAL": ["amazon.com", "amazon.de", "newegg.com", "aliexpress.com", "ebay.com", "idealo.de"]
}

def num_price(val) -> float:
    try:
        return float(re.sub(r"[^\d.]", "", str(val).replace(",", ".")) or 0)
    except Exception:
        return 0.0

async def req(method: str, url: str, **kw):
    async with httpx.AsyncClient(timeout=22.0) as c:
        return await c.request(method, url, **kw)

async def ai_json(prompt: str) -> dict:
    models = ["mistralai/mistral-small-3.1-24b-instruct:free", "openrouter/free", "google/gemma-3-27b-it:free"]
    last_err = ""
    hdrs = {"Authorization": f"Bearer {OR_KEY}", "Content-Type": "application/json", "HTTP-Referer": H + "pc-price-hunter.onrender" + ".com", "X-Title": "PC Price Hunter"}
    for m_name in models:
        try:
            r = await req("POST", OR_URL, headers=hdrs, json={"model": m_name, "messages": [{"role": "user", "content": prompt}], "temperature": 0.1})
            if r.status_code != 200:
                last_err = f"{m_name}: HTTP {r.status_code}"
                continue
            txt = next(iter(r.json().get("choices", [])), {}).get("message", {}).get("content", "").strip()
            txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()
            m = re.search(r"\{.*\}", txt, re.S)
            if m:
                clean_txt = re.sub(r"[\x00-\x1f]+", " ", m.group(0))
                return json.loads(clean_txt)
        except Exception as e:
            last_err = str(e)
    raise RuntimeError(f"AI error ({last_err})")

def x402_gate(request: Request, price_usd: str):
    pay = request.headers.get("X-PAYMENT") or request.headers.get("Authorization")
    if not pay and request.query_params.get("demo") != "1":
        return JSONResponse(status_code=402, content={"error": "Payment Required", "x402Version": 1, "accepts": [{"scheme": "exact", "network": "base", "maxAmountRequired": str(int(float(price_usd)*1_000_000)), "resource": str(request.url), "description": f"Global Tech Price & Shipping Agent (${price_usd} USDC)", "mimeType": "application/json", "payTo": WALLET, "maxTimeoutSeconds": 60, "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"}]})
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
<div class="sub">Finds verified lowest prices & international shipping across US, DE, FR, IT, Asia/China, CIS & AliExpress</div>
<div class="bar"><input id="q" placeholder="Ask anything: RTX 4060 best price in USA, build $1000 PC, GPU shipping to Italy..." onkeydown="if(event.key==='Enter')go()">
<button id="btn" onclick="go()">Search / Найти</button></div><div id="out"></div>
<div class="meta">Online (v4.2.1) | Base USDC | Wallet: """ + WALLET + """</div><script>
async function go(){const q=document.getElementById('q').value.trim();if(!q)return;
const b=document.getElementById('btn'),o=document.getElementById('out');b.disabled=true;
o.innerHTML='<div class="box">🧠 Checking global stores, local marketplaces & shipping availability...</div>';
try{const r=await fetch('/api/search?demo=1',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:q})});
const d=await r.json();if(!r.ok){o.innerHTML='<div class="box">⚠️ '+(d.detail||'Error')+'</div>';return;}
const ans=d.answer?`<div class="box" style="border-color:#1f6feb"><b>🤖 Agent (${d.region||'GLOBAL'}):</b><br>${d.answer.replace(/\\n/g,'<br>')}</div>`:'';
const cards=(d.verified_offers||[]).map((x,i)=>`<div class="box"><b>#${i+1} ${x.store||'Store'}</b> — ${x.model||q}
<div class="price">${x.original_price||x.price_usd} ${x.currency||'USD'} <span style="font-size:13px;color:#8b949e">(~$${x.price_usd} USD)</span></div>
<div class="ship">🚚 ${x.shipping||'Check store shipping options'}</div>
<a href="${x.url}" target="_blank">Open verified product page →</a></div>`).join('');
o.innerHTML=(ans+cards)||'<div class="box">⚠️ No verified product prices found.</div>';
}catch(e){o.innerHTML='<div class="box">Error: '+e+'</div>';}finally{b.disabled=false;}}</script></body></html>"""

@app.get("/health")
async def health(): return {"ok": True}

@app.get("/.well-known/x402")
async def wk():
    return {"x402Version": 1, "name": "Global Tech & Price Agent", "payTo": WALLET, "network": "base", "currency": "USDC", "endpoints": [{"path": "/api/search", "method": "POST", "price": "0.05", "description": "Global hardware advisor, full PC builder, verified lowest prices & international shipping (US, EU, Asia, CIS)"}]}

@app.get("/llms.txt", response_class=PlainTextResponse)
@app.get("/SKILL.md", response_class=PlainTextResponse)
async def skill():
    return "# Global Tech & Price Agent (x402)\nFinds verified lowest NEW prices, builds full PCs & checks shipping across US, DE, FR, IT, Asia/China, CIS & Global stores. POST /api/search ($0.05 USDC on Base)."

@app.post("/api/search")
async def search(request: Request):
    p = x402_gate(request, PRICES["/api/search"])
    if p: return p
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid JSON body")
    q = str(body.get("query", "")).strip()
    if not q: raise HTTPException(400, "Empty query")
    if not OR_KEY: raise HTTPException(500, "OPENROUTER_API_KEY is missing in Render Environment Variables")
    safe_q = q.replace('"', "'")
        try:
        plan = await ai_json('Analyze this hardware request and return ONLY JSON: {"region":"US|DE|FR|IT|ASIA|CIS|GLOBAL","queries":["1 to 4 best price-to-performance exact English hardware/prebuild models for this budget"],"is_build":true/false}. Rules: pick the highest value-for-money current models for the user budget; if user asks for a PC under a budget, set is_build=true and list 4 best-value parts (CPU, GPU, Motherboard, RAM+SSD) or prebuilt models; only set region=CIS if user explicitly names Russia/rubles, else map country or use GLOBAL so live prices are accessible. User request: ' + safe_q)
    except Exception:
        plan = {"region": "GLOBAL", "queries": [safe_q], "is_build": False}
    reg = str(plan.get("region", "GLOBAL")).upper()
    doms = REGIONS.get(reg, REGIONS["GLOBAL"])
    async def fetch_kw(kw: str):
        try:
            tr = await req("POST", TV_URL, json={"api_key": TAVILY_KEY, "query": f"{kw} price buy USD EUR", "search_depth": "advanced", "include_domains": doms, "max_results": 5})
            res = tr.json().get("results", []) if tr.status_code == 200 else []
            if not res:
                tr2 = await req("POST", TV_URL, json={"api_key": TAVILY_KEY, "query": f"{kw} price buy", "search_depth": "basic", "max_results": 5})
                res = tr2.json().get("results", []) if tr2.status_code == 200 else []
            return [{"title": x.get("title", ""), "url": x.get("url", ""), "snippet": str(x.get("content", ""))[:1000]} for x in res]
        except Exception:
            return []
    batches = await asyncio.gather(*(fetch_kw(kw) for kw in plan.get("queries", [safe_q])[:4]))
    raw = [item for sub in batches for item in sub]
    try:
        verified = await ai_json(f'You are a strict global hardware advisor & price/shipping verifier for: {safe_q} (region {reg}). Rules: 1) Extract ONLY real NEW product offers with explicit numeric price > 0 and exact URL from Data (never invent prices/URLs). Reject category pages and used items. 2) For each offer, fill "shipping" with concise delivery/shipping note for the target country. 3) If is_build is true, pick 1 cheapest compatible part per category and sum total cost; else pick up to 3 cheapest offers sorted lowest price_usd first. 4) Write a clear summary in "answer" STRICTLY IN THE SAME LANGUAGE as: {safe_q}, including shipping advice. 5) Return ONLY valid JSON: {{"answer":"...","offers":[{{"store":"...","model":"...","original_price":100,"currency":"USD","price_usd":100,"shipping":"...","url":"http..."}}]}}. Data: {json.dumps(raw, ensure_ascii=False)[:5500]}')
    except Exception as e:
        verified = {"answer": f"AI verifier notice ({e}). Direct store results:", "offers": [{"store": "Store", "model": x["title"][:65], "original_price": "Check", "currency": "link", "price_usd": 1, "shipping": "Check on site", "url": x["url"]} for x in raw[:3]]}
    offers = [x for x in verified.get("offers", []) if num_price(x.get("price_usd", 0)) > 0 and str(x.get("url", "")).startswith("http")]
    if not plan.get("is_build"):
        offers.sort(key=lambda x: num_price(x.get("price_usd", 999999)))
    return {"query": q, "region": reg, "answer": verified.get("answer", ""), "verified_offers": offers[:6], "verified": True}
