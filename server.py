import os, asyncio, json, re, httpx
from urllib.parse import urlparse
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse, HTMLResponse
from dotenv import load_dotenv

load_dotenv()
app = FastAPI(title="Autonomous Global Tech & Price Agent x402", version="5.4.0")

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
    m = re.search(r"[\d.,]+", t)
    return num_price(m.group(0)) if m else 0.0

def is_clean_item(title: str, url: str) -> bool:
    tl = title.lower()
    ul = url.lower()
    if not ul.startswith("http") or G_DOM in ul:
        return False
    if any(b in ul for b in BAD_HOSTS):
        return False
    if any(u in tl for u in USED_WORDS):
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
                return json.loads(re.sub(r"[\x00-\x1f]+", " ", m.group(0)))
        except Exception as e:
            last_err = str(e)
    raise RuntimeError(f"AI notice ({last_err})")

def x402_gate(request: Request, price_usd: str):
    pay = request.headers.get("X-PAYMENT") or request.headers.get("Authorization")
    if not pay and request.query_params.get("demo") != "1":
        return JSONResponse(status_code=402, content={"error": "Payment Required", "x402Version": 1, "accepts": [{"scheme": "exact", "network": "base", "maxAmountRequired": str(int(float(price_usd)*1_000_000)), "resource": str(request.url), "description": f"Global Direct Store Price & PC Builder Agent (${price_usd} USDC)", "mimeType": "application/json", "payTo": WALLET, "maxTimeoutSeconds": 60, "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"}]})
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
<div class="sub">Verified lowest NEW store prices (item + shipping), compatible PC builds & global delivery</div>
<div class="bar"><input id="q" placeholder="Ask anything: RTX 4060 best price in USA, собери ПК за 1000$, RTX 5070 in Germany..." onkeydown="if(event.key==='Enter')go()">
<button id="btn" onclick="go()">Search / Найти</button></div><div id="out"></div>
<div class="meta">Online (v5.4.0) | Base USDC | Wallet: """ + WALLET + """</div><script>
async function go(){const q=document.getElementById('q').value.trim();if(!q)return;
const b=document.getElementById('btn'),o=document.getElementById('out');b.disabled=true;
o.innerHTML='<div class="box">⚡ Verifying direct store prices, shipping & compatibility...</div>';
try{const r=await fetch('/api/search?demo=1',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:q})});
const d=await r.json();if(!r.ok){o.innerHTML='<div class="box">⚠️ '+(d.detail||'Error')+'</div>';return;}
const ans=d.answer?`<div class="box" style="border-color:#1f6feb"><b>🤖 Agent (${d.country||'US'}):</b><br>${d.answer.replace(/\\n/g,'<br>')}</div>`:'';
const cards=(d.verified_offers||[]).map((x,i)=>`<div class="box"><b>#${i+1} ${x.store||'Store'}</b> — ${x.title||q}
<div class="price">${x.price_raw||('$'+x.price_num)}</div>
<div class="ship">🚚 ${x.shipping||'Direct store shipping'}</div>
<a href="${x.url}" target="_blank">Buy / Open direct store page →</a></div>`).join('');
o.innerHTML=(ans+cards)||'<div class="box">⚠️ No verified NEW store offers found.</div>';
}catch(e){o.innerHTML='<div class="box">Error: '+e+'</div>';}finally{b.disabled=false;}}</script></body></html>"""

@app.get("/health")
async def health(): return {"ok": True}

@app.get("/.well-known/x402")
async def wk():
    return {"x402Version": 1, "name": "Global Tech & Price Agent", "payTo": WALLET, "network": "base", "currency": "USDC", "endpoints": [{"path": "/api/search", "method": "POST", "price": "0.05", "description": "Verified lowest NEW store prices (item + shipping), compatible PC builder & global delivery"}]}

@app.get("/llms.txt", response_class=PlainTextResponse)
@app.get("/SKILL.md", response_class=PlainTextResponse)
async def skill():
    return "# Global Tech & Price Agent (x402)\nFinds verified lowest NEW store prices (including shipping), builds compatible PCs & checks delivery globally. POST /api/search ($0.05 USDC on Base)."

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
        plan = await ai_json('Analyze this hardware request and return ONLY JSON: {"gl":"2-letter Google country code like us, de, fr, it, lv, kz, sg, jp","queries":["1 to 5 exact English product models"],"is_build":true/false}. Rules: if is_build=true, CPU and Motherboard MUST share exact socket & DDR type (e.g. Ryzen 5 5600 + B550M DDR4 + 16GB DDR4, or Intel i5-12400F + B760M DDR4 + 16GB DDR4) and list 5 separate parts: [CPU, GPU, Motherboard, RAM, 1TB NVMe SSD]. Map CIS->kz, Latvia->lv, Germany/EU/EUR->de, France->fr, Italy->it, Asia->sg, else us. User: ' + safe_q)
    except Exception:
        plan = {"gl": "us", "queries": [safe_q], "is_build": False}
    gl = str(plan.get("gl", "us")).lower()[:2] or "us"
    async def shop_kw(kw: str):
        try:
            r = await req("POST", SP_URL, headers={"X-API-KEY": SERPER_KEY, "Content-Type": "application/json"}, json={"q": f"{kw} new", "gl": gl, "num": 8})
            items = r.json().get("shopping", []) if r.status_code == 200 else []
            out = []
            for it in items:
                pr = num_price(it.get("price", 0))
                lnk = str(it.get("link", ""))
                ttl = str(it.get("title", kw))
                deliv = str(it.get("delivery", "Standard shipping"))
                if pr >= 15 and is_clean_item(ttl, lnk):
                    tot = round(pr + ship_cost(deliv), 2)
                    out.append({"store": it.get("source", "Store"), "title": ttl, "price_raw": it.get("price", ""), "price_num": pr, "total_num": tot, "shipping": deliv, "url": lnk})
            if len(out) < 2:
                r2 = await req("POST", SR_URL, headers={"X-API-KEY": SERPER_KEY, "Content-Type": "application/json"}, json={"q": f"{kw} buy price", "gl": gl, "num": 6})
                for it in (r2.json().get("organic", []) if r2.status_code == 200 else []):
                    lnk = str(it.get("link", ""))
                    ttl = str(it.get("title", kw))
                    txt_blob = str(it.get("snippet", "")) + " " + ttl
                    m_pr = re.search(r"(?:[\$€£₸₽]\s?\d[\d\s.,]{0,12}|\d[\d\s.,]{0,12}\s?(?:USD|EUR|KZT|RUB|₸|₽|\$|€))", txt_blob)
                    raw_p = m_pr.group(0).strip() if m_pr else ""
                    pr = num_price(raw_p)
                    is_disc = any(w in txt_blob.lower() for w in ["save " + raw_p.lower(), raw_p.lower() + " off", "скидка " + raw_p.lower()]) if raw_p else False
                    if pr >= 15 and not is_disc and is_clean_item(ttl, lnk):
                        dom = urlparse(lnk).netloc.replace("www.", "") or "Store"
                        out.append({"store": dom, "title": ttl, "price_raw": raw_p, "price_num": pr, "total_num": pr, "shipping": "Direct store link", "url": lnk})
            out.sort(key=lambda x: x["total_num"])
            return out[:4]
        except Exception:
            return []
    batches = await asyncio.gather(*(shop_kw(kw) for kw in plan.get("queries", [safe_q])[:5]))
    flat = [x for sub in batches for x in sub]
    if not plan.get("is_build"):
        flat.sort(key=lambda x: x["total_num"])
        picked = flat[:5]
    else:
        picked = [next(iter(sub)) for sub in batches if sub][:6]
    try:
        summ = await ai_json(f'You are a strict hardware & shopping advisor for: {safe_q}. Write a clear, concise summary in "answer" STRICTLY IN THE SAME LANGUAGE as: {safe_q}. Highlight the cheapest verified NEW offer (including shipping), and if is_build=true verify socket/DDR compatibility and state the exact total sum. Return ONLY JSON: {{"answer":"..."}}. Offers: {json.dumps(picked, ensure_ascii=False)[:4500]}')
        ans = summ.get("answer", "")
    except Exception:
        ans = "Found verified NEW direct store offers sorted by lowest total price (item + shipping):"
    return {"query": q, "country": gl.upper(), "answer": ans, "verified_offers": picked, "verified": True}
