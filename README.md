# Prakriti

## Why I Am Building Prakriti

Most pharmacogenomics (PGx) tests, reference panels, and guideline benchmarks were built around European cohorts. In South Asia — where drug-metabolizing allele frequencies can differ dramatically and tuberculosis, cardiovascular, and anticoagulation therapies touch hundreds of millions of lives — that gap creates two quiet problems:

1. **Missing markers look identical to "normal" results.** A panel can list a gene without testing the variants that matter most in Indian populations, or drop a site because of quality filters, and a black-box report can still imply reassurance.
2. **Overconfident tools hide uncertainty.** Unverified coordinates, strand flips, unphased genotypes, and recycled population priors get smoothed over into crisp-sounding labels ("low risk", "high risk", "South Asian score") that are not supported by the underlying evidence.

**My mission with Prakriti is to build an honest, transparent, evidence-first pharmacogenomics evaluation platform centered on South Asia** — one that shows *exactly* which markers an assay covers, which observations survived quality checks, what the published peer-reviewed cohorts actually counted, and where the evidence stops.

### What I Am Doing Today vs. What I Want to Do Next

I believe in separating what works **today** from what I am **building next** — no exaggerated claims, no synthetic numbers disguised as validation.

**What Prakriti does right now (`panel-2.0`):**
- **Compares assay marker inventories against published drug research** across five curated medication topics (Isoniazid, Clopidogrel, Ibuprofen, Warfarin, Simvastatin) using only public rsIDs.
- **Separates panel design from observed genotypes** using deterministic synthetic GRCh38 controls (complete, missing site, unresolved phase, all-reference) in VCF, gzip VCF, or forward-strand TSV format.
- **Fails closed on uncertainty:** missing, filtered, incompatible, unphased multi-site, or non-GRCh38 records stay explicitly unresolved instead of defaulting to reference or guessing a star allele.
- **Traces every population number to its source denominator:** eight ExAC comparison rows ([PMC6200732, Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC6200732/)) and raw genotype counts for three `NAT2` markers across six Andhra Pradesh groups ([PMC4785517, Table 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC4785517/)) are kept strictly separate — never pooled, and never used to guess ancestry or personal risk.
- **Reconciles curated panel markers against live authoritative databases** via an automated reference-data sync pipeline (Ensembl GRCh38 / 1000 Genomes Phase 3, CPIC `pair_view`, and gnomAD v4) with SHA-256 verification and anomaly detection for unobserved alternate alleles.

**What I want to build next:**
- **Correct and version the panel (`panel-2.1`):** resolve the verified `TPMT` `rs1142345` alternate-allele mismatch (`T>G` → `T>C` for `TPMT*3C`) and formally retire the quarantined `HLA-B` `rs2844682` reverse-strand placeholder (`C>T` vs GRCh38 `G>A`).
- **Support real-world GRCh38 VCFs:** accept URI-style `##reference` headers (such as 1000 Genomes high-coverage files), handle multiallelic splitting explicitly, and add indexed/streaming extraction for whole-genome VCFs larger than 32 MiB.
- **Move from small example patterns to full allele-definition calling:** integrate versioned PharmVar/CPIC allele tables — starting with `NAT2` haplotypes (crucial for Indian isoniazid/TB research), `TPMT`, `SLCO1B1`, `CYP2C19`, and `CYP2C9` — while preserving strict abstention for phasing and structural variants.
- **Evaluate rigorously on real, properly verified South Asian cohorts:** replace legacy helper scripts (and remove the mislabeled non-SAS sample `HG01880` and GRCh37 AIM coordinates) with verified South Asian reference samples and blinded external PharmCAT comparisons.
- **Clean up legacy scaffolding:** retire unused stub modules, empty root JSON placeholders, stale `.env.example` keys, and ad-hoc probe scripts so the repository stays lean and auditable.

> Prakriti is for **research education and panel comparison only**. It does not diagnose, predict personal risk or ancestry, prescribe, or establish whether a medication is safe. Keep personal genomes out of the demo.

---

## Live Screenshots

Captured directly from the isolated Docker Compose stack (`compose.demo.yaml`, PostgreSQL 16 + FastAPI + Next.js, `pgx-evidence-1`, digest prefix `74dbd6d1c407`) in headless Chrome with zero console or page errors:

### 1. Landing Page — Medication Topics Loaded from PostgreSQL
![Prakriti landing page showing the five medication topics loaded from PostgreSQL](docs/screenshots/home.png)

### 2. Isoniazid Panel Gap & Published South Asian Genotype Counts
An intentionally incomplete 5-marker TB assay inventory flags `rs1799930` as `excluded` (`5 / 6 in panel`), displays the ExAC comparison bars separately, and lets reviewers verify the raw Andhra Pradesh Table 3 genotype counts (`38/92 = 41.304%` for Reddy).
![Panel review for Isoniazid showing 5 of 6 markers included, rs1799930 excluded, ExAC comparison bars, and Andhra Pradesh Table 3 counts](docs/screenshots/panel-isoniazid.png)

### 3. Clopidogrel — Missing Evidence vs. Panel Design
All three `CYP2C19` sites are on the assay (`3 / 3 in panel`), yet `rs4986893` was not observed (`2 / 3 observed`). The example pattern is explicitly withheld instead of assuming reference.
![Panel review for Clopidogrel showing 3 of 3 markers included, 2 of 3 observed, rs4986893 missing, and pattern withheld](docs/screenshots/panel-clopidogrel-missing.png)

### 4. Report View — Unresolved Phase Fails Closed
All 18 synthetic sites were observed (`18 / 18 sites`), yet `CYP2C19` carries two changed sites (`rs4244285` and `rs4986893`). Prakriti withholds the `CYP2C19` pattern rather than guessing phase, while showing the single-site `CYP2C9` `*2/*2` example independently.
![Report view for the unresolved-phase synthetic sample showing 18 of 18 sites observed and CYP2C19 pattern withheld](docs/screenshots/report-unresolved.png)

### 5. Mobile Responsive View (`390px`)
Checked at `390×844` with zero horizontal overflow:

<img src="docs/screenshots/panel-mobile.png" alt="Mobile view of Isoniazid panel review at 390px width" width="320" />

---

## Run the Demo

With Docker Desktop running in Linux container mode, run this from the repository root:

```sh
docker compose -f compose.demo.yaml up --build -d --wait
```

Open [Prakriti](http://127.0.0.1:3000) or [start with the isoniazid study](http://127.0.0.1:3000/panel?drug=Isoniazid). The first build downloads the base images and dependencies. No cloud keys are required. Set `PRAKRITI_DEMO_PORT` before starting if port 3000 is busy.

The isolated Compose project starts PostgreSQL 16, applies the migrations, imports a versioned public evidence snapshot and checks its SHA-256 digest before serving requests. The Next.js server proxies requests to FastAPI. Only the loopback web port is exposed. File uploads are disabled. To stop, run `docker compose -f compose.demo.yaml down`. The public evidence volume persists.

## Two-Minute Walkthrough

1. **Look for gaps in a TB research panel.** Select Isoniazid and keep "Marker list only". Open "Paste a panel’s marker IDs" and enter this deliberately incomplete assay inventory:

   ```text
   rs1041983, rs1801280, rs1799929, rs1208, rs1799931
   ```

   Prakriti finds five of the six markers compared in the [2025 Indian TB study](https://pmc.ncbi.nlm.nih.gov/articles/PMC11948353/). The excluded marker is `rs1799930`. An identifier list contains no genotype or phenotype information.

2. **Trace a frequency to its denominator.** Select `rs1799930`. The ExAC comparison and the Andhra Pradesh genotype counts come from separate studies. In the first row of [Table 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC4785517/), 17 GG, 20 GA and 9 AA observations yield 38 A copies out of 92. Inspect the other rows, then export the review as JSON. A marker's frequency cannot establish a drug effect.

3. **Separate missing evidence from incomplete panel design.** Reset to topic sites, choose Clopidogrel and select "Synthetic · Complete panel". Uncheck `rs4986893` and the example pattern disappears. Reset again and select "Synthetic · Missing site". All three sites are on the assay but only two were observed. "Unresolved phase" has all three observations and still withholds the pattern.

4. **Inspect the supporting records.** Open the original report for the per-gene observations, linked sources and PDF. The PDF describes the original sample. The JSON export records the panel comparison, evidence release and digest, including any exclusions.

## What Is Measured

| Question | Evidence | Boundary |
|---|---|---|
| Which studied markers are on my assay? | Intersection of a supplied inventory with the medication’s reviewed marker set | Coverage of selected study sites only — never clinical sensitivity. |
| Which observations can be used? | One single-sample GRCh38 VCF, gzip VCF or synthetic forward-strand TSV | Absent, excluded, mismatched and filtered records stay distinct. |
| Can an example pattern be shown? | Two restricted models for `CYP2C19` and `CYP2C9` | `REF` describes observed reference bases only. Other star alleles and structural variants remain unresolved. |
| How frequent was the allele in the cited cohorts? | Eight ExAC comparison rows and genotype counts for three `NAT2` markers across six study groups | No pooling, ancestry score or personal risk adjustment. |
| Do the panel coordinates match authoritative databases? | Automated snapshot reconciling all 17 `RESEARCH_SITES` against Ensembl GRCh38 (1000G Phase 3), CPIC `pair_view`, and gnomAD v4 | Flags discrepancies (such as unobserved configured `ALT` alleles) without silently mutating pinned literature data. |

[Reference data](apps/api/data/evidence.json) includes five curated medication topics. The catalog supplies the medication list, sources and study sites. Coverage, accepted genotypes, exclusions, counts, frequencies from genotype totals and example patterns are computed per request. An absent frequency row is reported as unavailable. See [methods and sources](CLINICAL_METHODOLOGY.md) for scope and limitations.

## Automated Reference-Data Synchronization

Prakriti keeps **immutable literature citations** ([`apps/api/data/evidence.json`](apps/api/data/evidence.json)) strictly separate from **live-synced authoritative database snapshots** ([`apps/api/data/references.json`](apps/api/data/references.json)). The runtime API never makes external network calls while handling user requests.

The sync module ([`apps/api/services/reference_sync.py`](apps/api/services/reference_sync.py)) and CLI ([`scripts/sync_references.py`](scripts/sync_references.py)) query only the curated catalog and panel markers (never user-submitted IDs):

- **Ensembl REST API (GRCh38):** checks exact assembly, chromosome, position, forward strand, allele string, and reconciles 1000 Genomes Phase 3 (`SAS`, `EUR`, `EAS`) counts against reported frequencies. Confirms the Ensembl release number did not change mid-run.
- **CPIC API (`pair_view`):** reconciles every `(drug, gene)` topic pair for `cpiclevel`, `clinpgxlevel`, guideline name, and HTTPS URL.
- **gnomAD v4 GraphQL API (optional via `--skip-gnomad`):** fetches separate `genome` and `exome` overall and `sas` counts (never pooled), explicitly distinguishing `"Variant not found"` from zero frequencies and fatal GraphQL errors.
- **Integrity & anti-regression guards:** canonical SHA-256 checksum, catalog and panel digests, timezone-aware monotonic timestamp/release checks, atomic temp-file writes, and refusal to drop previously recorded cohort counts, gnomAD records, or CPIC levels on overlapping entries.
- **Allele anomaly warnings:** if a configured `ALT` allele has zero observations in 1000G Phase 3 (or returns `"Variant not found"` in gnomAD v4) while another alternate allele is observed, it records an explicit `allele_warnings` entry — catching subtle bugs like `TPMT` `rs1142345` (`T>G` vs canonical `T>C`) that plain dbSNP allele-string checks miss.

```sh
# Validate the committed snapshot offline against evidence.json and panel.py
python scripts/sync_references.py --check

# Fail if any panel marker has an allele warning (e.g. rs1142345 T>G)
python scripts/sync_references.py --check --strict-alleles

# Refresh from Ensembl, CPIC, and gnomAD v4 (use --skip-gnomad for Ensembl + CPIC only)
python scripts/sync_references.py
```

The scheduled GitHub Actions workflow ([`.github/workflows/references.yml`](.github/workflows/references.yml)) validates the committed snapshot offline on updates and refreshes a weekly artifact (Mondays 03:17 UTC) with a diff summary. The API exposes the validated local snapshot (when present) at `GET /panel/references`.

## Engineering

- [Parsers](apps/api/services/file_parsers.py) stream bounded input and reconcile identity and bases to a [GRCh38 demonstration panel](apps/api/services/panel.py).
- [Evidence validation](apps/api/services/evidence.py) checks marker identity, test allele, cohort alignment, duplicates and denominators. [Release loading](apps/api/data/release.py) rejects a changed or missing snapshot in PostgreSQL mode. The server reads that snapshot at startup and never writes sample data to the research tables.
- [Reference sync](apps/api/services/reference_sync.py) verifies all 17 non-quarantined panel sites against Ensembl, CPIC, and gnomAD v4 without mutating `evidence.json`.
- [Panel review](apps/api/services/panel_review.py) joins those sources with the selected assay and optional report. [FastAPI](apps/api/routers/panel.py) serves the catalog, comparisons, and read-only reference metadata. The [Next.js client](apps/web/src/app/panel/page.tsx) checks responses using Zod and exports the current result.
- [CI](.github/workflows/ci.yml) runs unit and API tests, migrates an empty PostgreSQL database, repeats imports, builds the client and exercises the Docker stack through Chromium.

### Example API Requests

In Docker mode, inspect [the catalog](http://127.0.0.1:3000/api/panel/catalog), [the synced reference index](http://127.0.0.1:3000/api/panel/references), or send the following JSON to `POST /api/panel/review`. Omit `session_id` for inventory-only review. An omitted or null `markers` field requests the full topic set. An empty list deliberately includes no sites.

```json
{"drug":"Clopidogrel","markers":["rs4244285","rs4986893","rs12248560"],"session_id":"missing"}
```

This returns `included=3`, `observed=2`, `status=incomplete` and an empty pattern list. Each site has a reason. The API accepts up to 10,000 public rsIDs. Counts of duplicate and out-of-scope identifiers are returned separately. Use only public inventory IDs.

## Run Without Docker

Use Python 3.12 and Node.js 22. In the repository root, create a virtual environment with `python -m venv .venv`. Activate it with `.\.venv\Scripts\Activate.ps1` on Windows or `source .venv/bin/activate` on macOS or Linux.

```sh
python -m pip install -r apps/api/requirements-dev.txt
cd apps/api
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

From the repository root in a second terminal, start the web app:

```sh
cd apps/web
npm ci
npm run dev -- --hostname 127.0.0.1
```

[The web app](http://127.0.0.1:3000) and [API docs](http://127.0.0.1:8000/docs) are available locally. The default API uses the same bundled release without external services. No `.env` file is necessary.

## Verify the Claims

With the virtual environment active, run from the repository root:

```sh
python -m pytest -q
python -I -S scripts/audit_panel.py
python scripts/compare_published.py
python scripts/sync_references.py --check
python -I -S scripts/audit_panel.py --benchmark
python scripts/generate_sample_vcfs.py --out demo-inputs
```

The [published-example check](scripts/compare_published.py) projects five sites from each of two reference reports, then compares four example phenotype labels. It exposes exactly where an allele label cannot be compared. It does not run PharmCAT or estimate clinical accuracy. The separate [audit](scripts/audit_panel.py) preserves 21 checks from the review of [035a70b](https://github.com/rauni-rainy/pharmacogenomics-Eval/commit/035a70b163b90c3c3f57adc858dfe1b5babac7af). The optional benchmark reads one million simple synthetic records followed by 18 targets. It times only parsing with one warm-up and five measured runs per encoding.

### Optional Browser Regression

The [Playwright check](scripts/browser_smoke.cjs) exercises the production client and real loopback API in public and local modes. It checks all four reports, a 390-pixel viewport, evidence lookup, upload, a PDF response, access from a second browser context and deletion. From the root, keep the Python environment active, free ports 8000 and 3194, and build with the default API URL:

```sh
npm --prefix apps/web run build
npm install --prefix scripts --no-save --package-lock=false playwright@1.60.0
node scripts/node_modules/playwright/cli.js install chromium
node scripts/browser_smoke.cjs
```

You can use a locally installed Chrome executable by setting `PRAKRITI_TEST_BROWSER` to its absolute path. The optional `PRAKRITI_TEST_PYTHON` variable selects a Python executable.

## Optional Local Upload Exercise

Public mode exposes built-in examples only. For a local test, generate the synthetic files above. In the API terminal, set a random process variable before starting Uvicorn, then use the displayed key in the local upload form. Keep both servers bound to loopback and use one API worker.

```powershell
$env:PRAKRITI_LOCAL_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
Write-Output $env:PRAKRITI_LOCAL_TOKEN
```

The key enables upload initialization. A separate per-session HttpOnly cookie controls chunk writes, report reads, PDF generation and deletion. Uploads are limited to 32 MiB with 5 MiB chunks. The parser caps expansion at 256 MiB and each line at 1 MiB. Six jobs can exist in one process. Finalization clears buffered chunks even on analysis failure. Sessions expire 15 minutes after creation with periodic cleanup, or can be cleared earlier. Process restart loses the jobs.

This mode lacks multi-user accounts, production access controls and a verified retention policy. Use only synthetic files. Local downloads, logs and any historical database records remain outside the in-memory cleanup. To disable local uploads, stop the server, run `Remove-Item Env:PRAKRITI_LOCAL_TOKEN` in that PowerShell terminal and restart it.

## Optional Research Utilities

The demo does not read the historical database tables (`pgx_variants`, `cpic_guidelines`, `sas_frequencies`, etc.). For a disposable PostgreSQL 16 database, use `docker compose up -d db` and set `DATABASE_URL` explicitly to the isolated database before running migrations or seeds. The compose development URL is `postgresql+asyncpg://prakriti:prakriti@127.0.0.1:5432/prakriti`. Avoid an existing database or volume containing unrelated data.

```sh
cd apps/api
python -m alembic upgrade head
cd ../..
python scripts/seed_pgx_variants.py --gene CYP2C19
```

Both the database seed and the reference sync exclude the unverified `HLA-B` fixture (`rs2844682`), leaving 17 eligible records. The seed preserves other rows and rejects coordinate conflicts. The optional [source exporter](scripts/fetch_all_reference_data.py) writes ad-hoc JSON snapshots for manual review. The [comparison tool](scripts/validate_against_pharmcat.py) requires a separately reviewed, versioned manifest. No external concordance rate has been established.

The previous report shape, persisted session IDs and background-job workflow are incompatible with this version. Upgrade the web and API together.
