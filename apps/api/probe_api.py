import asyncio, httpx
async def probe():
    gene = 'CYP2C19'
    phenotype_aliases = ['poor metabolizer', 'pm', 'poor']
    async with httpx.AsyncClient(timeout=30) as client:
        r1 = await client.get('https://api.cpicpgx.org/v1/guideline', params={'genes': f'cs.{{"{gene}"}}'})
        guidelines = r1.json()
        print(f'Found {len(guidelines)} guidelines for {gene}')
        
        for g in guidelines:
            gid = g['id']
            r2 = await client.get('https://api.cpicpgx.org/v1/recommendation', params={'guidelineid': f'eq.{gid}'})
            recs = r2.json()
            for rec in recs:
                phens = rec.get('phenotypes', {})
                gene_pheno = phens.get(gene, '').lower()
                if any(a in gene_pheno for a in phenotype_aliases):
                    drug_id = rec.get('drugid')
                    r3 = await client.get('https://api.cpicpgx.org/v1/drug', params={'drugid': f'eq.{drug_id}'})
                    drug_name = r3.json()[0]['name'] if r3.status_code == 200 and r3.json() else 'Unknown'
                    print(f'Match: {drug_name} - {rec.get("drugrecommendation")[:50]}')
asyncio.run(probe())
