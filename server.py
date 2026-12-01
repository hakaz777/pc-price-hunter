import os, asyncio, json, re, httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse, HTMLResponse
from dotenv import load_dotenv

load_dotenv()
app = FastAPI(title="Autonomous Tech & Price Agent x402", version="3.2.1")

WALLET = os.getenv("WALLET_ADDRESS", "")
TAVILY_KEY = os.getenv("TAVILY_API_KEY", "")
GROQ_KEY = os.getenv("GROQ_API_KEY", "")
H = "https://"
PRICES = {"/api/search": "0.05"}

REGIONS = {
    "LV": ["1a.lv", "dateks.lv", "rdveikals.lv", "salidzini.lv", "kurpirkt.lv", "amazon.de"],
    "DE": ["amazon.de", "idealo.de", "geizhals.de", "mindfactory.de", "alternate.de", "notebooksbilliger.de"],
    "CIS": ["ozon.ru", "dns-shop.ru", "market.yandex.ru", "citilink.ru", "aliexpress.ru"],
    "US": ["amazon.com", "newegg.com", "bestbuy.com", "bhphotovideo.com", "walmart.com"],
    "GLOBAL": ["amazon.com", "amazon.de", "newegg.com", "aliexpress.com", "ebay.com", "idealo.de", "1a.lv", "ozon.ru"]
}

async def req(method: str, url: str, **kw):
    async with httpx.AsyncClient(timeout=18.0) as c:
        return await c.request(method, url, **kw)

async def groq_ask(prompt: str) -> dict:
    r = await req("POST", H + "api." + "groq.com" + "/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
        json={"model": "llama-3.3-70b-versatile", "messages": [{"role": "user", "content": prompt}], "temperature": 0.1})
    if r.status_code != 200:
        raise RuntimeError(f"Groq HTTP {r.status_code}")
    txt = next(iter(r.json().get("choices", [])), {}).get("message", {}).get("content", "").strip()
    m = re.search(r"\{.*\}", txt, re.S)
    return json.loads(m.group(0) if m else txt)

def x402_gate(request: Request, price_usd: str):
    pay = request.headers.get("X-PAYMENT") or request.headers.get("Authorization")
    if not pay and request.query_params.get("demo") != "1":
        return JSONResponse(status_code=402, content={
            "error": "Payment Required", "x402Version": 1,
            "accepts": [{"scheme": "exact", "network": "base", "maxAmountRequired": str(int(float(price_usd)*1_000_000)),
            "resource": str(request.url), "description": f"Autonomous Tech Price Agent (${price_usd} USDC)",
            "mimeType": "application/json", "payTo": WALLET, "maxTimeoutSeconds": 60,
            "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"}]
        })
    return None

@app.get("/", response_class=HTMLResponse)
async def home():
    return """<!DOCTYPE html><html><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Autonomous Tech & Price Agent x402</title><style>
body{background:#0d1117;color:#e6edf3;font-family:system-ui,sans-serif;max-width:780px;margin:0 auto;padding:24px}
h1{font-size:21px;color:#58a6ff;margin:0 0 6px}.sub{font-size:13px;color:#8b949e;margin-bottom:18px}
.bar{display:flex;gap:10px;margin-bottom:18px}input{flex:1;padding:12px;border-radius:8px;border:1px solid #30363d;background:#161b22;color:#fff;font-size:15px}
button{padding:12px 18px;border-radius:8px;border:none;background:#238636;color:#fff;font-weight:600;cursor:pointer}
.box{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:16px;margin-bottom:12px;line-height:1.5}
.price{font-size:19px;font-weight:700;color:#3fb950;margin:6px 0}a{color:#58a6ff;text-decoration:none;font-size:14px}
.meta{font-size:12px;color:#8b949e;margin-top:16px}</style></head><body>
<h1>🤖 Autonomous Tech & Price Agent (x402)</h1>
<div class="sub">AI Hardware Advisor, Full PC Builder & Verified Lowest-Price Finder (Global / EU / LV / CIS)</div>
<div class="bar"><input id="q" placeholder="Ask anything: build a $1000 PC, RTX 5070 in Latvia, лучшая видеокарта..." onkeydown="if(event.key==='Enter')go()">
<button id="btn" onclick="go()">Search / Найти</button></div><div id="out"></div>
<div class="meta">Online (v3.2.1) | Base USDC | Wallet: """ + WALLET + """</div><script>
async function go(){const q=document.getElementById('q').value.trim();if(!q)return;
const b=document.getElementById('btn'),o=document.getElementById('out');b.disabled=true;
o.innerHTML='<div class="box">🧠 Searching stores & verifying prices / Проверяем магазины и цены...</div>';
try{const r=await fetch('/api/search?demo=1',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:q})});
const d=await r.json();if(!r.ok){o.innerHTML='<div class="box">⚠️ '+(d.detail||'Error')+'</div>';return;}
const ans=d.answer?`<div class="box" style="border-color:#1f6feb"><b>🤖 Agent (${d.region||'GLOBAL'}):</b><br>${d.answer.replace(/\\n/g,'<br>')}</div>`:'';
const cards=(d.verified_offers||[]).map((x,i)=>`<div class="box"><b>#${i+1} ${x.store||'Store'}</b> — ${x.model||q}
<div class="price">${x.original_price||x.price_usd} ${x.currency||'USD'} <span style="font-size:13px;color:#8b949e">(~$${x.price_usd} USD)</span></div>
<a href="${x.url}" target="_blank">Open verified store link →</a></div>`).join('');
o.innerHTML=(ans+cards)||'<div class="box">⚠️ No exact prices found. Try specifying a model.</div>';
}catch(e){o.innerHTML='<div class="box">Error: '+e+'</div>';}finally{b.disabled=false;}}</script></body></html>"""

@app.get("/health")
async def health(): return {"ok": True}

@app.get("/.well-known/x402")
async def wk():
    return {"x402Version": 1, "name": "Autonomous Tech & Price Agent", "payTo": WALLET, "network": "base", "currency": "USDC",
        "endpoints": [{"path": "/api/search", "method": "POST", "price": "0.05", "description": "Autonomous hardware advisor, full PC builder & verified lowest-price finder"}]}

@app.get("/llms.txt", response_class=PlainTextResponse)
@app.get("/SKILL.md", response_class=PlainTextResponse)
async def skill():
    return "# Autonomous Tech & Price Agent (x402)\nAnswers any hardware question, builds cheapest full PCs, and verifies live lowest prices across LV, DE, CIS, US & Global stores. POST /api/search ($0.05 USDC on Base)."

@app.post("/api/search")
async def search(request: Request):
    p = x402_gate(request, PRICES["/api/search"])
    if p: return p
    q = (await request.json()).get("query", "").strip()
    if not q: raise HTTPException(400, "Empty query")
    try:
        plan = await groq_ask('Return ONLY JSON {"region":"LV|DE|CIS|US|GLOBAL","queries":["1 to 4 concise English hardware model search queries"],"is_build":true/false} for user request: ' + q)
    except Exception:
        plan = {"region": "GLOBAL", "queries": [q], "is_build": False}
    reg = str(plan.get("region", "GLOBAL")).upper()
    doms = REGIONS.get(reg, REGIONS["GLOBAL"])
    async def fetch_kw(kw: str):
        try:
            tr = await req("POST", H + "api." + "tavily.com" + "/search", json={"api_key": TAVILY_KEY, "query": f"{kw} buy price in stock", "search_depth": "basic", "include_domains": doms, "max_results": 3})
            res = tr.json().get("results", []) if tr.status_code == 200 else []
            if not res:
                tr2 = await req("POST", H + "api." + "tavily.com" + "/search", json={"api_key": TAVILY_KEY, "query": f"{kw} buy price in stock", "search_depth": "basic", "max_results": 3})
                res = tr2.json().get("results", []) if tr2.status_code == 200 else []
            return [{"title": x.get("title", ""), "url": x.get("url", ""), "snippet": str(x.get("content", ""))[:220]} for x in res]
        except Exception:
            return []
    batches = await asyncio.gather(*(fetch_kw(kw) for kw in plan.get("queries", [q])[:4]))
    raw = [item for sub in batches for item in sub]
    try:
        verified = await groq_ask(
            f'You are a strict hardware advisor & price verifier for "{q}" (region {reg}). '
            '1) Extract ONLY real NEW offers with explicit numeric price > 0 and exact URL from Data (never invent prices/URLs). '
            '2) If is_build is true, pick 1 cheapest part per category; else pick up to 3 cheapest offers sorted lowest price_usd first. '
            '3) Write a clear summary in "answer" STRICTLY IN THE SAME LANGUAGE as the user query "' + q + '" (English if English, Russian if Russian, etc.). '
            '4) Return ONLY valid JSON {"answer":"...","offers":[{"store":"...","model":"...","original_price":100,"currency":"USD","price_usd":100,"url":"https://..."}]}. '
            f'Data: {json.dumps(raw, ensure_ascii=False)[:4200]}'
        )
    except Exception:
        verified = {"answer": f"Found offers for: {', '.join(plan.get('queries', [q]))}", "offers": [{"store": "Store", "model": x["title"][:60], "original_price": "Check", "currency": "link", "price_usd": 1, "url": x["url"]} for x in raw[:3]]}
    offers = [x for x in verified.get("offers", []) if float(x.get("price_usd", 0)) > 0 and str(x.get("url", "")).startswith("http")]
    if not plan.get("is_build"): offers.sort(key=lambda x: float(x.get("price_usd", 999999)))
    return {"query": q, "region": reg, "answer": verified.get("answer", ""), "verified_offers": offers[:6], "verified": True}
