import asyncio, httpx, datetime, os

async def run_scout():
    os.makedirs("reports", exist_ok=True)
    targets = ["https://x402scan.com", "https://x402.org"]
    report_lines = [f"# Web4 Agent Market Scout Report ({datetime.date.today()})\n"]
    async with httpx.AsyncClient(timeout=20.0) as client:
        for url in targets:
            try:
                r = await client.get(f"https://jina.ai{url}")
                if r.status_code == 200:
                    report_lines.append(f"## Source: {url}\n{r.text[:3000]}\n---\n")
            except Exception as e:
                report_lines.append(f"## Source: {url} (Error: {e})\n")
    fname = f"reports/scout_{datetime.date.today()}.md"
    with open(fname, "w") as f:
        f.write("\n".join(report_lines))
    print(f"Saved market digest to {fname}")

if __name__ == "__main__":
    asyncio.run(run_scout())
