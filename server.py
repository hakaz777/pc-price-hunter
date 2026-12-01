import os, base64, asyncio, json, httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse
from dotenv import load_dotenv

load_dotenv()
app = FastAPI(title="PC, GPU & Electronics Price Hunter x402", version="2.3.0")

WALLET = os.getenv("WALLET_ADDRESS", "")
TAVILY_KEY = os.getenv("TAVILY_API_KEY", "")
GROQ_KEY = os.getenv("GROQ_API_KEY", "")
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")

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

async def ai_clean_offers(query: str, raw_results: list):
    prompt = (
        f"You are a strict global PC hardware price-comparison engine. User query (any language): '{query}'. "
        f"Rules: 1) Exclude used, renewed, refurbished, broken items, or search pages without an exact product price. "
        f"2) Estimate approximate price_usd for fair comparison across currencies (EUR, USD, RUB, etc.). "
        f"3) Sort strictly from LOWEST price_usd to HIGHEST and return ONLY Top-3 cheapest NEW offers. "
        f"4) Output ONLY a valid JSON array with keys: rank, store, model, original_price, currency, price_usd, url. "
        f"Search data: {json.dumps(raw_results)[:5000]}"
    )
    if GROQ_KEY:
        try:
            r = await safe_request("POST", "https://groq.com",
                headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
                json={"model": "llama-3.3-70b-versatile", "messages": [{"role": "user", "content": prompt}], "temperature": 0.0})
            if r.status_code == 200:
                txt = r.json()["choices"][0]["message"]["content"].strip()
                txt = txt.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
                offers = json.loads(txt)
                offers.sort(key=lambda x: float(x.get("price_usd", 999999)))
                return {"engine": "groq-llama-3.3-70b", "cheapest_top3": offers[:3]}
        except Exception: pass
    if GEMINI_KEY:
        try:
            r = await safe_request("POST", f"https://googleapis.com{GEMINI_KEY}",
                headers={"Content-Type": "application/json"},
                json={"contents": [{"parts": [{"text": prompt}]}]})
            if r.status_code == 200:
                txt = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                txt = txt.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
                offers = json.loads(txt)
                offers.sort(key=lambda x: float(x.get("price_usd", 999999)))
                return {"engine": "gemini-flash-latest", "cheapest_top3": offers[:3]}
        except Exception: pass
    return {"engine": "fallback", "cheapest_top3": []}

@app.get("/")
async def root():
    return {"status": "online", "agent": "PC, GPU & Electronics Price Hunter x402", "version": "2.3.0", "network": "Base USDC", "wallet": WALLET}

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
    r = await safe_request("GET", f"https://frankfurter.app{amount}&from={from_curr.upper()}&to={to_curr.upper()}")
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
async def analyze(request: Request):
    p = check_x402_payment(request, PRICES["/api/page-analyze"])
    if p: return p
    d = await request.json()
    u = d.get("url", "")
    if not u: raise HTTPException(400, "Missing url")
    r = await safe_request("GET", f"https://jina.ai{u}")
    if r.status_code != 200: raise HTTPException(404, "Page unreachable")
    return {"url": u, "markdown_extract": r.text[:6000]}

@app.post("/api/search")
async def search(request: Request):
    p = check_x402_payment(request, PRICES["/api/search"])
    if p: return p
    d = await request.json()
    q = d.get("query", "").strip()
    if not q: raise HTTPException(400, "Empty query")
    domains = ["amazon.com", "amazon.de", "newegg.com", "aliexpress.com", "ebay.com", "idealo.de", "geizhals.eu", "bestbuy.com", "ozon.ru", "dns-shop.ru"]
    tr = await safe_request("POST", "https://" + "api." + "tavily.com" + "/search", json={"api_key": TAVILY_KEY, "query": f"{q} buy price in stock", "search_depth": "advanced", "include_domains": domains, "max_results": 8})
    res = tr.json().get("results", []) if tr.status_code == 200 and tr.text else []
    if not res: raise HTTPException(404, "No verified offers found")
    ai_res = await ai_clean_offers(q, res)
    return {"query": q, "best_deals": ai_res, "verified": True}
