# Prakriti — South Asian Pharmacogenomics Platform

Most pharmacogenomics tools were built for Western populations. That's not a criticism — it's just where the clinical research happened.

The PREPARE study, which proved that a 12-gene pharmacogenomics panel reduces adverse drug reactions by 30%, enrolled a cohort that was 97.7% European, Mediterranean, or Middle Eastern. The allele frequencies, metabolizer thresholds, and clinical guidelines in most PGx tools reflect that population.

India has 1.4 billion people with distinct genetic patterns. A few that matter clinically:
- **CYP2C19\*3**, a loss-of-function allele affecting clopidogrel (heart) and antidepressant metabolism, appears at 4.5% frequency in South Asian populations vs 1.4% globally.
- **HLA-B\*15:02**, which causes severe Stevens-Johnson syndrome with carbamazepine, is 8.5x more common in South Asian populations. The FDA mandates testing before prescribing carbamazepine in Asian patients. Most South Asian patients aren't tested.
- **NAT2** slow acetylator status affects isoniazid metabolism — the primary drug for TB treatment. India has the highest TB burden globally. There is no consumer pharmacogenomics tool that surfaces this connection.

I spent the last few months building Prakriti, a web platform that takes a VCF genomic file or 23andMe export and generates Drug Response Cards calibrated specifically against South Asian allele frequencies from gnomAD's SAS subset and the 1000 Genomes South Asian populations.

## What It Does

- Runs diplotype calling on 9 pharmacogenes (CYP2C19, NAT2, HLA-B, CYP2D6, CYP2C9, VKORC1, TPMT, SLCO1B1, DPYD)
- Cross-references CPIC guidelines and PharmGKB annotations
- Calibrates interpretation against South Asian population frequencies
- Generates a shareable physician-facing clinical summary
- Flags the TB drug (isoniazid/NAT2) connection directly — something no existing tool does for this population

## What It Isn't

A clinical diagnostic tool. It's an educational platform, and the disclaimer is prominent. The path to clinical-grade validation involves studies, regulatory pathways, and clinical expertise far beyond what a second-year student builds over a few months.

## About the Author

I'm a B.Tech Biotechnology student at NIT Durgapur. I built this because the gap is real and the tools to start closing it exist. If you're working in precision medicine, health equity, or pharmacogenomics research and want to look at the methodology or the code, I'd genuinely appreciate the feedback.

---

## Technical Architecture

Prakriti employs an asynchronous, pipeline-driven architecture to ingest, parse, and translate genomics into clinical insights.

- **Frontend:** Next.js 14 (App Router), Tailwind CSS, Framer Motion, Recharts
- **Backend:** Python FastAPI, SQLAlchemy (asyncpg)
- **Database:** PostgreSQL (Alembic Migrations)
- **Bioinformatics:** `cyvcf2` (VCF parsing)
- **AI Integration:** Google Gemini API (`google-generativeai`)

## Pipeline Workflow

```text
[Upload VCF/CSV] -> [cyvcf2 Parser] -> [Ancestry Estimator]
                                              |
                                              v
[Drug Response Cards] <- [SAS Calibrator] <- [Diplotype Caller]
       |
       v
[Gemini LLM Summary] -> [CPIC/PharmGKB Database] -> [Medication Cross-Check]
```

## Running Locally

1. **Set up Environment Variables:**
   Rename `.env.example` to `.env` and insert your `GEMINI_API_KEY`.
   ```bash
   cp .env.example .env
   ```

2. **Start Infrastructure:**
   ```bash
   docker-compose up -d
   ```

3. **Run Migrations & Seed DB:**
   ```bash
   cd apps/api
   alembic upgrade head
   python scripts/seed_cpic.py
   python scripts/seed_gnomad_sas.py
   ```

4. **Start the Platform:**
   - **Backend:** `uvicorn main:app --reload`
   - **Frontend:** `cd apps/web && npm run dev`

## Disclaimer

This repository and its outputs are for **educational and research purposes only**. It does not constitute medical advice, diagnosis, or treatment. Pharmacogenomics results should be discussed with a qualified healthcare provider or clinical pharmacist before making any changes to prescribed medications.
