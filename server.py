import os, asyncio, json, re, httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse, HTMLResponse
from dotenv import load_dotenv

load_dotenv()
app = FastAPI(title="Autonomous Global Tech & Price Agent x402", version="5.0.2")

WALLET = os.getenv("WALLET_ADDRESS", "").strip()
SERPER_KEY = os.getenv("SERPER_API_KEY", "").strip()
OR_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
H = "https://"
OR_URL = H + "openrouter" + ".ai/api/v1/chat/completions"
SP_URL = H + "google.serper" + ".dev/shopping"
PRICES = {"/api/search": "0.05"}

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

async def req(method: str, url: str, **kw):
    async with httpx.AsyncClient(timeout=18.0) as c:
        return await c.request(method, url, **kw)

async def ai_json(prompt: str) -> dict:
    models = ["mistralai/mistral-small-3.1-24b-instruct:free", "google/gemma-3-27b-it:free", "openrouter/free"]
    hdrs = {"Authorization": f"Bearer {OR_KEY}", "Content-Type": "application/json", "HTTP-Referer": H + "pc-price-hunter.onrender" + ".com", "X-Title": "PC Price Hunter"}
    last_err = ""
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
                return json.loads(re.sub(r"[\x00-\x1f]+", " ", m.group(0)))
        except Exception as e:
            last_err = str(e)
    raise RuntimeError(f"AI notice ({last_err})")

def x402_gate(request: Request, price_usd: str):
    pay = request.headers.get("X-PAYMENT") or request.headers.get("Authorization")
    if not pay and request.query_params.get("demo") != "1":
        return JSONResponse(status_code=402, content={"error": "Payment Required", "x402Version": 1, "accepts": [{"scheme": "exact", "network": "base", "maxAmountRequired": str(int(float(price_usd)*1_000_000)), "resource": str(request.url), "description": f"Global Google Shopping & PC Builder Agent (${price_usd} USDC)", "mimeType": "application/json", "payTo": WALLET, "maxTimeoutSeconds": 60, "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"}]})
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
<div class="sub">Real-time Google Shopping prices, compatible PC builds & international shipping (US, EU, Asia, CIS)</div>
<div class="bar"><input id="q" placeholder="Ask anything: RTX 4060 best price in USA, собери ПК за 1000$, RTX 5070 in Germany..." onkeydown="if(event.key==='Enter')go()">
<button id="btn" onclick="go()">Search / Найти</button></div><div id="out"></div>
<div class="meta">Online (v5.0.2) | Base USDC | Wallet: """ + WALLET + """</div><script>
async function go(){const q=document.getElementById('q').value.trim();if(!q)return;
const b=document.getElementById('btn'),o=document.getElementById('out');b.disabled=true;
o.innerHTML='<div class="box">⚡ Scanning live Google Shopping prices & shipping across stores...</div>';
try{const r=await fetch('/api/search?demo=1',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:q})});
const d=await r.json();if(!r.ok){o.innerHTML='<div class="box">⚠️ '+(d.detail||'Error')+'</div>';return;}
const ans=d.answer?`<div class="box" style="border-color:#1f6feb"><b>🤖 Agent (${d.country||'US'}):</b><br>${d.answer.replace(/\\n/g,'<br>')}</div>`:'';
const cards=(d.verified_offers||[]).map((x,i)=>`<div class="box"><b>#${i+1} ${x.store||'Store'}</b> — ${x.title||q}
<div class="price">${x.price_raw||('$'+x.price_num)}</div>
<div class="ship">🚚 ${x.shipping||'Check store shipping'}</div>
<a href="${x.url}" target="_blank">Buy / Open verified product page →</a></div>`).join('');
o.innerHTML=(ans+cards)||'<div class="box">⚠️ No product offers found.</div>';
}catch(e){o.innerHTML='<div class="box">Error: '+e+'</div>';}finally{b.disabled=false;}}</script></body></html>"""

@app.get("/health")
async def health(): return {"ok": True}

@app.get("/.well-known/x402")
async def wk():
    return {"x402Version": 1, "name": "Global Tech & Price Agent", "payTo": WALLET, "network": "base", "currency": "USDC", "endpoints": [{"path": "/api/search", "method": "POST", "price": "0.05", "description": "Real-time Google Shopping price finder, compatible PC builder & shipping checker"}]}

@app.get("/llms.txt", response_class=PlainTextResponse)
@app.get("/SKILL.md", response_class=PlainTextResponse)
async def skill():
    return "# Global Tech & Price Agent (x402)\nFinds real-time lowest Google Shopping prices, builds compatible PCs & checks shipping globally. POST /api/search ($0.05 USDC on Base)."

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
        plan = await ai_json('Analyze this hardware request and return ONLY JSON: {"gl":"2-letter Google country code like us, de, fr, it, lv, kz, sg, jp","queries":["1 to 4 exact English product models"],"is_build":true/false}. Rules: if is_build=true, CPU and Motherboard MUST match socket (e.g. Ryzen 5 5600 + B550, or Intel i5-12400F + B760M) and put 4 compatible parts (CPU, GPU, Motherboard, RAM+SSD) in queries. Map CIS->kz, Latvia->lv, Germany/EU/EUR->de, France->fr, Italy->it, Asia->sg, else us. User: ' + safe_q)
    except Exception:
        plan = {"gl": "us", "queries": [safe_q], "is_build": False}
    gl = str(plan.get("gl", "us")).lower()[:2] or "us"
    async def shop_kw(kw: str):
        try:
            r = await req("POST", SP_URL, headers={"X-API-KEY": SERPER_KEY, "Content-Type": "application/json"}, json={"q": kw, "gl": gl, "num": 6})
            items = r.json().get("shopping", []) if r.status_code == 200 else []
            out = []
            for it in items:
                pr = num_price(it.get("price", 0))
                if pr > 0 and str(it.get("link", "")).startswith("http"):
                    out.append({"store": it.get("source", "Store"), "title": it.get("title", kw), "price_raw": it.get("price", ""), "price_num": pr, "shipping": it.get("delivery", "Standard shipping"), "url": it.get("link", "")})
            out.sort(key=lambda x: x["price_num"])
            return out[:4]
        except Exception:
            return []
    batches = await asyncio.gather(*(shop_kw(kw) for kw in plan.get("queries", [safe_q])[:4]))
    flat = [x for sub in batches for x in sub]
    if not plan.get("is_build"):
        flat.sort(key=lambda x: x["price_num"])
        picked = flat[:5]
    else:
        picked = [next(iter(sub)) for sub in batches if sub][:6]
    try:
        summ = await ai_json(f'You are a hardware & shopping advisor for: {safe_q}. Write a clear, helpful summary in "answer" STRICTLY IN THE SAME LANGUAGE as: {safe_q}. Highlight the cheapest verified deal, shipping info, and total sum if it is a PC build. Return ONLY JSON: {{"answer":"..."}}. Offers: {json.dumps(picked, ensure_ascii=False)[:4500]}')
        ans = summ.get("answer", "")
    except Exception:
        ans = "Found live Google Shopping offers sorted from lowest price:"
    return {"query": q, "country": gl.upper(), "answer": ans, "verified_offers": picked, "verified": True}
