import asyncio, httpx
async def check_phenos():
    async with httpx.AsyncClient() as c:
        r1 = await c.get('https://api.cpicpgx.org/v1/guideline?genes=cs.{\"HLA-B\"}')
        guidelines = r1.json()
        print('HLA-B guidelines:', len(guidelines))
        if guidelines:
            r2 = await c.get('https://api.cpicpgx.org/v1/recommendation?guidelineid=eq.'+str(guidelines[0]['id']))
            print(r2.json()[0]['phenotypes'])

if __name__ == "__main__":
    asyncio.run(check_phenos())
