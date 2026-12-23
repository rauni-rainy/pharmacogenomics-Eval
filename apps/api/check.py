import asyncio, httpx
async def check_phenos():
    async with httpx.AsyncClient() as c:
        r1 = await c.get('https://api.cpicpgx.org/v1/guideline?genes=cs.{\"HLA-B\"}')
        guidelines = r1.json()
        print('HLA-B guidelines:', len(guidelines))
        for g in guidelines:
            r2 = await c.get('https://api.cpicpgx.org/v1/recommendation?guidelineid=eq.'+str(g['id']))
            for rec in r2.json():
                print('HLA-B Phenotypes:', rec.get('phenotypes', {}).get('HLA-B', ''))

if __name__ == "__main__":
    asyncio.run(check_phenos())
