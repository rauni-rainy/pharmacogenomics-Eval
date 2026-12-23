import httpx

payload = {
    'query': """
    query VariantQuery($variantId: String!, $datasetId: DatasetId!) {
      variant(variantId: $variantId, dataset: $datasetId) {
        variantId
        rsids
        genome {
          populations {
            id
            ac
            an
            af
          }
        }
        exome {
          populations {
            id
            ac
            an
            af
          }
        }
      }
    }
    """,
    'variables': {'variantId': '6-18130730-G-A', 'datasetId': 'gnomad_r4'}
}

if __name__ == "__main__":
    res = httpx.post('https://gnomad.broadinstitute.org/api', json=payload)
    print(res.status_code)
    print(res.text)
