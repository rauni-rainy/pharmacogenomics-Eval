# Prakriti

**A synthetic pharmacogenomics evidence explorer with South Asian population context.** Remove one observation from a sample and see exactly why a result disappears. Inspect the original bases, download the source fixture and compare allele frequencies across three published cohorts.

This is an educational software project. Use synthetic fixtures only. It has no clinical validation and provides no treatment, medication safety, dosing or ancestry assessment.

## Try the central experiment

After starting both services, open [the complete sample](http://127.0.0.1:3000/report/complete). Switch between the four controls and inspect the CYP2C19 evidence.

| Control | Accepted sites | CYP2C19 example | What changed |
|---|---:|---|---|
| Complete | 18/18 | `*1/*2` | One observed alternate base at rs4244285 |
| Missing site | 17/18 | Withheld | rs4986893 is absent. The parser never fills it with a reference call. |
| Unresolved phase | 18/18 | Withheld | Two changed sites exceed the model's scope even at full coverage. |
| Reference panel | 18/18 | `*1/*1` | Each site has an explicit reference genotype. |

The report evaluates two limited example models, CYP2C19 and CYP2C9. NAT2, TPMT, SLCO1B1, VKORC1 and an unverified synthetic HLA-B proxy show observations only. A coverage count includes the synthetic proxy. The [methods and evidence](CLINICAL_METHODOLOGY.md) explain the assumptions, sources and missing validation.

## Run locally

Use Python 3.12 and Node.js 22 with npm. Install dependencies once. The demo then runs locally without a database, cloud key, external model or reference download. Leave `PRAKRITI_LOCAL_TOKEN` unset. The legacy `.env.example` is unnecessary for this demo.

In the repository root, create and activate a virtual environment. In PowerShell use `.\.venv\Scripts\Activate.ps1` after the first command in place of the POSIX activation line.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r apps/api/requirements-dev.txt
cd apps/api
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

In a second terminal from the repository root, start the web app.

```sh
cd apps/web
npm ci
npm run dev -- --hostname 127.0.0.1
```

Open [Prakriti](http://127.0.0.1:3000), [API documentation](http://127.0.0.1:8000/docs) or the [missing-site JSON](http://127.0.0.1:8000/report/missing). The web app proxies `/api/*` to FastAPI. [Web setup](apps/web/README.md) covers the optional API base URL and production build.

## How the evidence flows

1. The [fixture generator](apps/api/services/samples.py) builds the same VCF and TSV records offered for download. No ignored genome files are required.
2. The [parsers](apps/api/services/file_parsers.py) stream plain or gzip data, verify the declared assembly and match observations to a fixed [panel](apps/api/services/panel.py). Missing, rejected and explicit reference observations remain separate.
3. The [pattern matcher](apps/api/services/diplotype_caller.py) returns a limited pattern, an indeterminate result with reasons, or coverage only.
4. A [typed report](apps/api/services/analysis_pipeline.py) supplies the JSON API and PDF. The Next.js client validates JSON with Zod. The summary uses deterministic counts. The study table stays identical across samples.

The evidence lookup recognizes the exact topics `clopidogrel` and `ibuprofen` after trimming and case folding. The states are `reference_only`, `insufficient_evidence` and `unsupported`. No state means a medication is safe.

## Reproduce the checks

From the repository root with the Python environment active, run the following.

```sh
python -m pytest -q
python -I -S scripts/audit_panel.py
python -I -S scripts/audit_panel.py --benchmark
python scripts/generate_sample_vcfs.py --out demo-inputs
```

The audit preserves 21 checks from the review of [035a70b](https://github.com/rauni-rainy/pharmacogenomics-Eval/commit/035a70b163b90c3c3f57adc858dfe1b5babac7af). That revision passed 4 of 21. Comparing final labels alone can hide two equally withheld results, so pytest separately exercises the underlying genotypes, all supported example patterns, rejected observations, report PDFs, client isolation and cleanup. See [expected controls](apps/api/data/sample_vcfs/sample_metadata.json).

The benchmark places all 18 targets after one million simple synthetic records and requires exact target recovery on every pass. It reports the median of five reads after one warm-up for plain and gzip VCF. It excludes HTTP, fixture creation, interpretation and PDF rendering. The benchmark is a parser workload, not an estimate of clinical accuracy or production capacity.

[CI](.github/workflows/ci.yml) checks Python, the standalone audit, PostgreSQL migrations and repeat seeding, plus a locked npm install, ESLint, TypeScript and a Next.js production build.

### Optional browser regression

The [Playwright check](scripts/browser_smoke.cjs) exercises the production client and real loopback API in public and local modes. It checks all four reports, a 390-pixel viewport, evidence lookup, upload, a PDF response, access from a second browser context and deletion. From the root, keep the Python environment active, free ports 8000 and 3194, and build with the default API URL.

```sh
npm --prefix apps/web run build
npm install --prefix scripts --no-save --package-lock=false playwright@1.60.0
node scripts/node_modules/playwright/cli.js install chromium
node scripts/browser_smoke.cjs
```

You can use a locally installed Chrome executable by setting `PRAKRITI_TEST_BROWSER` to its absolute path. The optional `PRAKRITI_TEST_PYTHON` variable selects a Python executable.

## Optional local upload exercise

Public mode exposes built-in examples only. For a local test, generate the synthetic files above. In the API terminal, set a random process variable before starting Uvicorn, then use the displayed key in the local upload form. Keep both servers bound to loopback and use one API worker.

```powershell
$env:PRAKRITI_LOCAL_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
Write-Output $env:PRAKRITI_LOCAL_TOKEN
```

The key enables upload initialization. A separate per-session HttpOnly cookie controls chunk writes, report reads, PDF generation and deletion. Uploads are limited to 32 MiB with 5 MiB chunks. The parser caps expansion at 256 MiB and each line at 1 MiB. Six jobs can exist in one process. Finalization clears buffered chunks even on analysis failure. Sessions expire 15 minutes after creation with periodic cleanup, or can be cleared earlier. Process restart loses the jobs.

This mode lacks multi-user accounts, production access controls and a verified retention policy. Use only synthetic files. Local downloads, logs and any historical database records remain outside the in-memory cleanup. To disable local uploads, stop the server, run `Remove-Item Env:PRAKRITI_LOCAL_TOKEN` in that PowerShell terminal and restart it.

## Optional research utilities

The demo does not read the historical database or initialize these integrations. For a disposable PostgreSQL 16 database, use `docker compose up -d db` and set `DATABASE_URL` explicitly to the isolated database before running migrations or seeds. The compose development URL is `postgresql+asyncpg://prakriti:prakriti@127.0.0.1:5432/prakriti`. Avoid an existing database or volume containing unrelated data.

```sh
cd apps/api
python -m alembic upgrade head
cd ../..
python scripts/seed_pgx_variants.py --dry-run --gene CYP2C19
python scripts/seed_pgx_variants.py --gene CYP2C19
```

Both the database seed and the external variant lookup exclude the unverified HLA-B fixture, leaving 17 eligible records. The seed preserves other rows and rejects coordinate conflicts. The optional [source exporter](scripts/fetch_all_reference_data.py) writes new JSON snapshots for manual review. It has no role in generating results. The [comparison tool](scripts/validate_against_pharmcat.py) requires a separately reviewed, versioned manifest. No external concordance rate has been established.

The previous report shape, persisted session IDs and background-job workflow are incompatible with this version. Upgrade the web and API together.
