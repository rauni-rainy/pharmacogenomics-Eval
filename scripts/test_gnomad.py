import httpx
import json

payload = {
    "query": """
    query VariantQuery($variantId: String!, $datasetId: DatasetId!) {
      variant(variantId: $variantId, dataset: $datasetId) {
        variantId
        rsids
      }
    }
    """,
    "variables": {"variantId": "10-94780544-A-G", "datasetId": "gnomad_r4"}
}

if __name__ == "__main__":
    res = httpx.post('https://gnomad.broadinstitute.org/api', json=payload)
    print(res.status_code)
    print(res.text)
