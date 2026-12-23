import asyncio, httpx, json
async def check_phenos():
    async with httpx.AsyncClient() as c:
        r1 = await c.get('https://api.cpicpgx.org/v1/guideline?genes=cs.{\"SLCO1B1\"}')
        guidelines = r1.json()
        if guidelines:
            r2 = await c.get('https://api.cpicpgx.org/v1/recommendation?guidelineid=eq.'+str(guidelines[0]['id']))
            for rec in r2.json()[:2]:
                print(json.dumps(rec, indent=2))

if __name__ == "__main__":
    asyncio.run(check_phenos())
