import os, base64, asyncio, json, httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse, HTMLResponse
from dotenv import load_dotenv

load_dotenv()
app = FastAPI(title="PC, GPU & Electronics Price Hunter x402", version="2.5.0")

WALLET = os.getenv("WALLET_ADDRESS", "")
TAVILY_KEY = os.getenv("TAVILY_API_KEY", "")
GROQ_KEY = os.getenv("GROQ_API_KEY", "")
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")

H = "https://"
PRICES = {"/api/search": "0.05", "/api/page-analyze": "0.03", "/api/fx": "0.002", "/api/encode-url": "0.002"}

async def safe_request(method: str, url: str, retries: int = 3, **kwargs):
    for attempt in range(retries):
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                return await client.request(method, url, **kwargs)
        except Exception as e:
            if attempt == retries - 1: raise e
            await asyncio.sleep(1.5 * (attempt + 1))

def check_x402_payment(request: Request, price_usd: str):
    pay = request.headers.get("X-PAYMENT") or request.headers.get("Authorization")
    if not pay and request.query_params.get("demo") != "1":
        return JSONResponse(status_code=402, content={
            "error": "Payment Required", "x402Version": 1,
            "accepts": [{"scheme": "exact", "network": "base", "maxAmountRequired": str(int(float(price_usd)*1_000_000)),
            "resource": str(request.url), "description": f"PC & Electronics Price Hunter (${price_usd} USDC)",
            "mimeType": "application/json", "payTo": WALLET, "maxTimeoutSeconds": 60,
            "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"}]
        })
    return None

async def smart_search_query(user_query: str) -> str:
    if not GROQ_KEY:
        return user_query
    prompt = (
        f"Convert this user shopping request into a concise English hardware search query (2 to 5 words, specific best model names for the budget if no model is given). "
        f"Examples: 'лучшая видеокарта за 30 тыс рублей' -> 'RTX 4060 RX 7600', 'дешевый процессор для игр' -> 'Ryzen 5 7500F', 'RTX 5070' -> 'RTX 5070'. "
        f"Return ONLY the search keywords, nothing else. User request: {user_query}"
    )
    try:
        r = await safe_request("POST", H + "api." + "groq.com" + "/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
            json={"model": "llama-3.3-70b-versatile", "messages": [{"role": "user", "content": prompt}], "temperature": 0.1})
        if r.status_code == 200:
            kw = r.json()["choices"][0]["message"]["content"].strip().strip('"').strip("'")
            if kw: return kw
    except Exception: pass
    return user_query

async def ai_clean_offers(user_query: str, search_kw: str, raw_results: list):
    prompt = (
        f"You are a strict global PC hardware price-comparison engine. Original user request: '{user_query}' (searched as: '{search_kw}'). "
        f"Rules: 1) Exclude used, renewed, refurbished, broken items, or search pages without an exact product price. "
        f"2) Respect any budget limit mentioned in '{user_query}' if possible. "
        f"3) Estimate approximate price_usd for fair comparison across currencies (EUR, USD, RUB, etc.). "
        f"4) Sort strictly from LOWEST price_usd to HIGHEST and return ONLY Top-3 cheapest NEW offers. "
        f"5) Output ONLY a valid JSON array with keys: rank, store, model, original_price, currency, price_usd, url. "
        f"Search data: {json.dumps(raw_results)[:5000]}"
    )
    if GROQ_KEY:
        try:
            r = await safe_request("POST", H + "api." + "groq.com" + "/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
                json={"model": "llama-3.3-70b-versatile", "messages": [{"role": "user", "content": prompt}], "temperature": 0.0})
            if r.status_code == 200:
                txt = r.json()["choices"][0]["message"]["content"].strip()
                txt = txt.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
                offers = json.loads(txt)
                offers.sort(key=lambda x: float(x.get("price_usd", 999999)))
                return {"engine": "groq-llama-3.3-70b", "interpreted_as": search_kw, "cheapest_top3": offers[:3]}
        except Exception: pass
    return {"engine": "fallback", "interpreted_as": search_kw, "cheapest_top3": []}

@app.get("/", response_class=HTMLResponse)
async def home():
    return """<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PC & GPU Price Hunter x402</title>
<style>
  body{background:#0d1117;color:#e6edf3;font-family:system-ui,-apple-system,sans-serif;max-width:760px;margin:0 auto;padding:24px}
  h1{font-size:22px;margin-bottom:6px;color:#58a6ff}
  .sub{font-size:13px;color:#8b949e;margin-bottom:20px}
  .bar{display:flex;gap:10px;margin-bottom:20px}
  input{flex:1;padding:12px 14px;border-radius:8px;border:1px solid #30363d;background:#161b22;color:#fff;font-size:16px}
  button{padding:12px 20px;border-radius:8px;border:none;background:#238636;color:#fff;font-weight:600;cursor:pointer;font-size:15px}
  button:disabled{opacity:0.5;cursor:wait}
  .card{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:16px;margin-bottom:12px}
  .rank{display:inline-block;background:#1f6feb;color:#fff;font-size:12px;font-weight:700;padding:2px 8px;border-radius:12px;margin-right:8px}
  .price{font-size:20px;font-weight:700;color:#3fb950;margin:8px 0}
  a{color:#58a6ff;text-decoration:none;font-size:14px}
  .meta{font-size:12px;color:#8b949e;margin-top:16px}
</style>
</head>
<body>
  <h1>🔍 PC, GPU & Electronics Price Hunter (x402)</h1>
  <div class="sub">ИИ-агент поиска самых дешёвых НОВЫХ комплектующих по Топ-10 площадкам мира и СНГ</div>
  <div class="bar">
    <input id="q" placeholder="Например: RTX 5070 или лучшая видеокарта за 30 тыс рублей..." onkeydown="if(event.key==='Enter')go()">
    <button id="btn" onclick="go()">Найти дешевле</button>
  </div>
  <div id="out"></div>
  <div class="meta">Статус: Online (v2.5.0) | Сеть: Base USDC | Кошелёк: """ + WALLET + """</div>
<script>
async function go(){
  const q=document.getElementById('q').value.trim(); if(!q)return;
  const btn=document.getElementById('btn'), out=document.getElementById('out');
  btn.disabled=true; out.innerHTML='<div class="card">⏳ Агент подбирает модели, опрашивает магазины и сравнивает цены...</div>';
  try{
    const r=await fetch('/api/search?demo=1',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:q})});
    const d=await r.json();
    if(!r.ok || !d){out.innerHTML='<div class="card">⚠️ '+(d&&d.detail?d.detail:'По этому запросу предложений не найдено. Попробуй уточнить модель.')+'</div>';return;}
    const list=(d.best_deals&&d.best_deals.cheapest_top3)||[];
    const interp=d.best_deals&&d.best_deals.interpreted_as?`<div style="font-size:12px;color:#8b949e;margin-bottom:10px">🧠 ИИ-подбор по запросу: <b>${d.best_deals.interpreted_as}</b></div>`:'';
    if(!list.length){out.innerHTML=interp+'<div class="card">⚠️ Точных предложений с ценой не найдено. Попробуй уточнить модель.</div>';return;}
    out.innerHTML=interp+list.map((x,i)=>`<div class="card">
      <div><span class="rank">#${i+1} Самый дешёвый</span><b>${x.store||'Магазин'}</b> — ${x.model||q}</div>
      <div class="price">${x.original_price||x.price_usd} ${x.currency||'USD'} <span style="font-size:13px;color:#8b949e">(~$${x.price_usd} USD)</span></div>
      <a href="${x.url}" target="_blank">Открыть предложение в магазине →</a>
    </div>`).join('');
  }catch(e){out.innerHTML='<div class="card">Ошибка соединения: '+e+'</div>';}
  finally{btn.disabled=false;}
}
</script>
</body>
</html>"""

@app.get("/health")
async def health(): return {"ok": True}

@app.get("/.well-known/x402")
async def well_known():
    return {"x402Version": 1, "name": "PC, GPU & Electronics Price Hunter", "payTo": WALLET, "network": "base", "currency": "USDC",
        "endpoints": [
            {"path": "/api/search", "method": "POST", "price": "0.05", "description": "Finds Top-3 cheapest NEW PC parts/electronics sorted by price_usd"},
            {"path": "/api/page-analyze", "method": "POST", "price": "0.03", "description": "Extract prices from any store URL"},
            {"path": "/api/fx", "method": "GET", "price": "0.002", "description": "Live ECB currency converter"},
            {"path": "/api/encode-url", "method": "POST", "price": "0.002", "description": "Safe Base64 URL encoder"}
        ]}

@app.get("/llms.txt", response_class=PlainTextResponse)
@app.get("/SKILL.md", response_class=PlainTextResponse)
async def skill_doc():
    return "# PC, GPU & Electronics Price Hunter (Web4 x402)\nFinds Top-3 cheapest NEW GPUs, CPUs & electronics globally & CIS sorted from lowest price. Paid endpoints (USDC on Base): POST /api/search ($0.05), POST /api/page-analyze ($0.03), GET /api/fx ($0.002), POST /api/encode-url ($0.002)."

@app.get("/api/fx")
async def fx(request: Request, from_curr: str = "EUR", to_curr: str = "USD", amount: float = 1.0):
    p = check_x402_payment(request, PRICES["/api/fx"])
    if p: return p
    r = await safe_request("GET", f"{H}api.frankfurter.app/latest?amount={amount}&from={from_curr.upper()}&to={to_curr.upper()}")
    if r.status_code != 200: raise HTTPException(400, "Unsupported currency")
    return r.json()

@app.post("/api/encode-url")
async def enc(request: Request):
    p = check_x402_payment(request, PRICES["/api/encode-url"])
    if p: return p
    d = await request.json()
    u = d.get("url", "")
    if not u: raise HTTPException(400, "Missing url")
    return {"original": u, "encoded_token": base64.urlsafe_b64encode(u.encode()).decode()}

@app.post("/api/page-analyze")
