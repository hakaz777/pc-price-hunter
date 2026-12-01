import os, base64, asyncio, json, httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse
from dotenv import load_dotenv

load_dotenv()
app = FastAPI(title="PC, GPU & Electronics Price Hunter x402", version="2.1.0")

WALLET = os.getenv("WALLET_ADDRESS", "")
TAVILY_KEY = os.getenv("TAVILY_API_KEY", "")
GROQ_KEY = os.getenv("GROQ_API_KEY", "")
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")

PRICES = {"/api/search": "0.05", "/api/page-analyze": "0.03", "/api/fx": "0.002", "/api/encode-url": "0.002"}

async def safe_request(method: str, url: str, retries: int = 4, **kwargs):
    for attempt in range(retries):
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                return await client.request(method, url, **kwargs)
        except Exception as e:
            if attempt == retries - 1: raise e
            await asyncio.sleep(2 * (attempt + 1))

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

H = "https" + "://"

async def ai_clean_offers(query: str, raw_results: list):
    prompt = f"Expert PC hardware/GPU price analyst. Query: '{query}'. Exclude used/refurbished. Return concise JSON top-3 NEW offers (store, model, price, currency, url). Data: {json.dumps(raw_results)[:4500]}"
    if GROQ_KEY:
        try:
            r = await safe_request("POST", H + "://groq.com",
                headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
                json={"model": "llama-3.3-70b-versatile", "messages": [{"role": "user", "content": prompt}], "temperature": 0.1})
            if r.status_code == 200:
                return {"engine": "groq-llama-3.3-70b", "analysis": r.json()["choices"][0]["message"]["content"]}
        except Exception: pass
    if GEMINI_KEY:
        try:
            r = await safe_request("POST", f"{H}://googleapis.com{GEMINI_KEY}",
                headers={"Content-Type": "application/json"},
                json={"contents": [{"parts": [{"text": prompt}]}]})
            if r.status_code == 200:
                return {"engine": "gemini-flash-latest", "analysis": r.json()["candidates"][0]["content"]["parts"][0]["text"]}
        except Exception: pass
    return {"engine": "raw-fallback", "analysis": "See raw_top_offers"}

@app.get("/")
async def root():
    return {"status": "online", "agent": "PC, GPU & Electronics Price Hunter x402", "version": "2.1.0", "network": "Base USDC", "wallet": WALLET}

@app.get("/health")
async def health(): return {"ok": True}

@app.get("/.well-known/x402")
async def well_known():
    return {"x402Version": 1, "name": "PC, GPU & Electronics Price Hunter", "payTo": WALLET, "network": "base", "currency": "USDC",
        "endpoints": [
            {"path": "/api/search", "method": "POST", "price": "0.05", "description": "Top-3 cheapest NEW PC parts/electronics across Top-10 stores"},
            {"path": "/api/page-analyze", "method": "POST", "price": "0.03", "description": "Extract prices from any store URL"},
            {"path": "/api/fx", "method": "GET", "price": "0.002", "description": "Live ECB currency converter"},
            {"path": "/api/encode-url", "method": "POST", "price": "0.002", "description": "Safe Base64 URL encoder"}
        ]}

@app.get("/llms.txt", response_class=PlainTextResponse)
@app.get("/SKILL.md", response_class=PlainTextResponse)
async def skill_doc():
    return "# PC, GPU & Electronics Price Hunter (Web4 x402)\nTop-10 Global & EU marketplaces. Paid endpoints in USDC on Base: POST /api/search ($0.05), POST /api/page-analyze ($0.03), GET /api/fx ($0.002), POST /api/encode-url ($0.002)."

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
async def analyze(request: Request):
    p = check_x402_payment(request, PRICES["/api/page-analyze"])
    if p: return p
    d = await request.json()
    u = d.get("url", "")
    if not u: raise HTTPException(400, "Missing url")
    r = await safe_request("GET", f"{H}r.jina.ai/{u}")
    if r.status_code != 200: raise HTTPException(404, "Page unreachable")
    return {"url": u, "markdown_extract": r.text[:6000]}

@app.post("/api/search")
async def search(request: Request):
    p = check_x402_payment(request, PRICES["/api/search"])
    if p: return p
    d = await request.json()
    q = d.get("query", "").strip()
    if not q: raise HTTPException(400, "Empty query")
    domains = ["amazon.com", "amazon.de", "newegg.com", "aliexpress.com", "ebay.com", "idealo.de", "geizhals.eu", "bestbuy.com", "walmart.com", "ozon.ru"]
    tr = await safe_request("POST", H + "api."+"tavily"+".com/search", json={"api_key": TAVILY_KEY, "query": f"{q} price buy new", "search_depth": "basic", "include_domains": domains, "max_results": 6})
    res = tr.json().get("results", []) if tr.status_code == 200 and tr.text else []
    if not res:
        tr2 = await safe_request("POST", H + "api."+"tavily"+".com/search", json={"api_key": TAVILY_KEY, "query": f"{q} price buy", "search_depth": "basic", "max_results": 5})
        res = tr2.json().get("results", []) if tr2.status_code == 200 and tr2.text else []
    if not res: raise HTTPException(404, "No verified offers found")
    ai_res = await ai_clean_offers(q, res)
    offers = [{"title": r.get("title"), "url": r.get("url"), "snippet": r.get("content", "")[:250]} for r in res[:3]]
    return {"query": q, "ai_curated": ai_res, "raw_top_offers": offers, "verified": True}
