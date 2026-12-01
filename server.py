import os, asyncio, json, httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse, HTMLResponse
from dotenv import load_dotenv

load_dotenv()
app = FastAPI(title="Autonomous Tech & Price Agent x402", version="3.1.0")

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

async def groq_json(prompt: str):
    r = await req("POST", H + "api." + "groq.com" + "/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
        json={"model": "llama-3.3-70b-versatile", "messages": [{"role": "user", "content": prompt}], "temperature": 0.0, "response_format": {"type": "json_object"}})
    txt = next(iter(r.json().get("choices", [])), {}).get("message", {}).get("content", "{}").strip()
    return json.loads(txt)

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
    return """<!DOCTYPE html><html lang="ru"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Autonomous Tech & Price Agent x402</title><style>
body{background:#0d1117;color:#e6edf3;font-family:system-ui,sans-serif;max-width:780px;margin:0 auto;padding:24px}
h1{font-size:21px;color:#58a6ff;margin:0 0 6px}.sub{font-size:13px;color:#8b949e;margin-bottom:18px}
.bar{display:flex;gap:10px;margin-bottom:18px}input{flex:1;padding:12px;border-radius:8px;border:1px solid #30363d;background:#161b22;color:#fff;font-size:15px}
button{padding:12px 18px;border-radius:8px;border:none;background:#238636;color:#fff;font-weight:600;cursor:pointer}
.box{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:16px;margin-bottom:12px;line-height:1.5}
.price{font-size:19px;font-weight:700;color:#3fb950;margin:6px 0}a{color:#58a6ff;text-decoration:none;font-size:14px}
.meta{font-size:12px;color:#8b949e;margin-top:16px}</style></head><body>
<h1>🤖 Autonomous Tech & Price Agent (x402)</h1>
<div class="sub">Умный агент с самопроверкой цен: сборка ПК под бюджет, сравнение техники и поиск лучших цен</div>
<div class="bar"><input id="q" placeholder="Спроси что угодно: собери ПК за 1000$, RTX 5070 в Латвии, лучшая мышка..." onkeydown="if(event.key==='Enter')go()">
<button id="btn" onclick="go()">Спросить</button></div><div id="out"></div>
<div class="meta">Online (v3.1.0) | Base USDC | Wallet: """ + WALLET + """</div><script>
async function go(){const q=document.getElementById('q').value.trim();if(!q)return;
const b=document.getElementById('btn'),o=document.getElementById('out');b.disabled=true;
o.innerHTML='<div class="box">🧠 Агент планирует поиск, проверяет магазины и перепроверяет цены...</div>';
try{const r=await fetch('/api/search?demo=1',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:q})});
const d=await r.json();if(!r.ok){o.innerHTML='<div class="box">⚠️ '+(d.detail||'Ошибка')+'</div>';return;}
const ans=d.answer?`<div class="box" style="border-color:#1f6feb"><b>🤖 Ответ агента:</b><br>${d.answer.replace(/\\n/g,'<br>')}</div>`:'';
const cards=(d.verified_offers||[]).map((x,i)=>`<div class="box"><b>#${i+1} ${x.store}</b> — ${x.model}
<div class="price">${x.original_price} ${x.currency} <span style="font-size:13px;color:#8b949e">(~$${x.price_usd} USD)</span></div>
<a href="${x.url}" target="_blank">Перейти в проверенный магазин →</a></div>`).join('');
o.innerHTML=ans+cards;}catch(e){o.innerHTML='<div class="box">Ошибка: '+e+'</div>';}finally{b.disabled=false;}}</script></body></html>"""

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
        plan = await groq_json('Plan a verified hardware search. Return JSON with keys "region" (LV, DE, CIS, US, or GLOBAL), "queries" (list of 1 to 5 concise English product search queries), "is_build" (boolean). User query: ' + q)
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
            return res
        except Exception:
            return []
    batches = await asyncio.gather(*(fetch_kw(kw) for kw in plan.get("queries", [q])[:5]))
    raw = [item for sub in batches for item in sub]
    verified = await groq_json(
        f'Verify facts and prices for "{q}" (region {reg}). Rules: '
        '1) ONLY include items with an explicit numeric price > 0 and valid URL from the search data (never invent prices or URLs). Exclude used/refurbished. '
        '2) If is_build is true, pick 1 cheapest part per category and sum total cost. Otherwise pick up to 3 cheapest offers sorted lowest price_usd first. '
        '3) Write a clear Russian summary in key "answer" explaining the build/choice, compatibility, and exact total cost. '
        '4) Return JSON with keys "answer" (string) and "offers" (list of objects with keys "store", "model", "original_price", "currency", "price_usd", "url"). '
        f'Data: {json.dumps(raw)[:6500]}'
    )
    offers = [x for x in verified.get("offers", []) if float(x.get("price_usd", 0)) > 0 and str(x.get("url", "")).startswith("http")]
    if not plan.get("is_build"): offers.sort(key=lambda x: float(x.get("price_usd", 999999)))
    return {"query": q, "region": reg, "answer": verified.get("answer", ""), "verified_offers": offers[:6], "verified": True}
