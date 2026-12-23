# Evidence and limits of panel-2.0

Prakriti is a synthetic demonstration of missing evidence in pharmacogenomics. The question it can answer is narrow. Given a known fixture, which observations survived parsing and which limited example pattern, if any, do they support?

This version has no clinical validation. It cannot establish an individual's complete diplotype, phenotype, ancestry, drug response, risk or dose. Use only generated controls.

## What counts as an observation

The [panel dictionary](apps/api/services/panel.py) lists 18 demonstration records. The two encodings share the same chromosome, one-based position, forward reference and alternate bases. Matching uses the position and checks the identifier when supplied. A conflicting ID or duplicate target rejects the input, even after all targets have been found.

| Accepted subset | Conditions | Consequences |
|---|---|---|
| Single-sample VCF v4 | Explicit `##reference=GRCh38` or `##reference=hg38`, one named sample, expected REF and ALT, diploid `GT` using 0 or 1 | Site FILTER and sample FT when declared must be `PASS`. Missing, filtered, incompatible and unsupported genotypes are withheld. |
| Synthetic four-column TSV | Header `# GRCh38, forward strand` followed by tab-separated rsID, chromosome, position and two bases | Bases are checked against the pinned panel. The format has no independent quality information. No general consumer-export compatibility is claimed. |
| Plain or gzip | UTF-8 with bounded lines and expanded size | Truncation, ambiguous assembly, multiple samples and incompatible formats fail explicitly. |

An absent record cannot establish a reference genotype. An explicit `0/0` at a compatible VCF record can. The parser retains raw genotype separators internally. The report shows the two observed bases and does not infer phase. No depth, genotype-quality, reference FASTA, structural-variant, copy-number or haplotype analysis is performed. The implementation is a restricted reader, not a general-purpose VCF validator.

## What the pattern labels mean

All listed sites for a gene must be observed. At most one distinct site may have alternate bases. If these conditions fail, the result is `indeterminate` with no diplotype or phenotype in the API. If they pass, each copy of the altered marker contributes its example label. Each remaining copy is shown as `REF` for the reference bases in this fixture. A reference pattern only describes the tested bases. Other alleles can yield the same observations.

| Gene | Example marker labels | Required evidence |
|---|---|---|
| CYP2C19 | rs4244285 A → `*2`, rs4986893 A → `*3`, rs12248560 T → `*17` | 3 accepted sites |
| CYP2C9 | rs1799853 T → `*2`, rs1057910 C → `*3` | 2 accepted sites |

The following lookup represents 12 examples in [the matcher](apps/api/services/diplotype_caller.py). The source tables support translating a known diplotype. They do not validate Prakriti's inference from a few markers.

| Example phenotype | CYP2C19 | CYP2C9 |
|---|---|---|
| Normal | `REF/REF` | `REF/REF` |
| Intermediate | `REF/*2`, `REF/*3` | `REF/*2`, `REF/*3`, `*2/*2` |
| Poor | `*2/*2`, `*3/*3` | `*3/*3` |
| Rapid | `REF/*17` | No example |
| Ultrarapid | `*17/*17` | No example |

References include [CPIC CYP2C19 and clopidogrel, 2022, Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC9287492/) and [CPIC CYP2C9 and NSAIDs, 2020, Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC8080882/). The CYP2C9 table explicitly revises `*2/*2` to intermediate. This project deliberately withholds combinations involving more than one changed site even when phase separators are present.

### Coverage-only records

NAT2 and TPMT lack haplotype resolution here. SLCO1B1 and VKORC1 each have one observed site. None of these genes receive phenotype or dose labels. The HLA-B row is a **synthetic placeholder** inherited from the audit fixture. The GRCh38 placement of rs2844682 has not been independently established here. Its presence counts toward fixture completeness only. No carrier result is produced. [NCBI Medical Genetics Summaries](https://www.ncbi.nlm.nih.gov/books/NBK385287/) describes limitations of these HLA proxies.

The [PharmCAT example report](https://pharmcat.clinpgx.org/examples/pharmcat.example2.report.html) provides coordinate and reference-base checks, including the forward G at NAT2 rs1208. Two additional NAT2 positions, rs1041983 and rs1799929, can be checked in [Scientific Reports, page 8](https://www.nature.com/articles/s41598-025-22941-z.pdf#page=8). These spot checks do not constitute an independently curated allele-definition release. See also the [PharmCAT input requirements](https://pharmcat.clinpgx.org/using/VCF-Requirements/).

## Medication-specific coverage

The [evidence catalog](apps/api/data/evidence.json) is a versioned selection of literature. The site lists below are deliberately bounded. They do not define the complete set of variants necessary for care. An assay can include a position without the supplied file containing a usable observation. With data present, both the panel and the parser must accept a marker before it counts as observed. Removing sites never creates a pattern. Inventory-only comparisons have no sample counts or phenotype.

| Topic | Basis for the selected markers | Scope |
|---|---|---|
| Isoniazid | [Thomas et al., 2025, methods](https://pmc.ncbi.nlm.nih.gov/articles/PMC11948353/) | Six NAT2 variants compared in the study. A six-site match does not establish an acetylator category. |
| Clopidogrel | [CPIC 2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC9287492/) | Three selected CYP2C19 sites in the demo model. |
| Ibuprofen | [CPIC 2020](https://pmc.ncbi.nlm.nih.gov/articles/PMC8080882/) | Two selected CYP2C9 sites in the demo model. |
| Warfarin | [CPIC 2017](https://pmc.ncbi.nlm.nih.gov/articles/PMC5546947/) | Selected CYP2C9 and VKORC1 sites only. The review omits other genes and non-genetic variables. |
| Simvastatin | [ODYSSEY OUTCOMES analysis, background](https://pmc.ncbi.nlm.nih.gov/articles/PMC9213083/) | The discussion of SLCO1B1 rs4149056 motivates this single-marker example. The study's own primary analysis concerns other statins. |

## Population evidence

The release stores two separate forms of evidence. Each is keyed by marker and test allele. Neither is a prior for the genotype model. No ancestry is inferred. The source links are fixed to published articles. The application performs no network lookup during interpretation.

- **ExAC comparison columns.** [Table 1 of the Punjabi Sikh study](https://pmc.ncbi.nlm.nih.gov/articles/PMC6200732/) lists frequencies for South Asian, non-Finnish European and East Asian comparison groups. Eight matching rows are included. These are rounded study frequencies. The group sizes (8,256, 33,370 and 4,327) are not the number of called alleles at each site. The original table's chromosome positions do not define the GRCh38 panel.
- **Andhra Pradesh study.** [Tables 2 and 3 of the 2014 study](https://pmc.ncbi.nlm.nih.gov/articles/PMC4785517/) specify alleles and genotype counts for rs1799929, rs1799930 and rs1799931. The JSON stores the three raw counts per marker per group in reference homozygote, heterozygote and alternate homozygote order. Group names and order follow the paper. They describe the authors’ samples only. They must never be used to assign someone to a population.
- **Calculation.** For counts `r, h, a`, the allele frequency is `(h + 2a) / (2 × (r + h + a))`. The release validator rejects negative or non-integer counts, empty denominators and inconsistent group dimensions. The test suite verifies the results against Table 3 to an absolute tolerance of 0.001. For example, the Balija rs1799931 counts give 2/68, or 0.02941, while the paper prints 0.030. The app displays the value computed from counts.

The two studies sampled different groups. Results are never combined. Frequencies cannot establish how many people will experience a drug effect. Sites without a matching row display an unavailable state. A published zero may reflect rounding.

## Reproducibility and limitations

A release consists of a version ID, cited study data and curated research topics. Its SHA-256 digest uses sorted JSON object keys and compact separators. The database seeder uses a transaction and an insert-on-conflict check, then validates the stored payload against the bundled release. Changes to an already seeded version stop the database-backed server. Review updates and use a new ID for changed data. No source is silently substituted when PostgreSQL mode is requested.

### Two published PharmCAT examples

The [fixture](apps/api/tests/fixtures/pharmcat_examples.json) contains the five CYP2C19/CYP2C9 genotype observations from each of [example 1](https://pharmcat.clinpgx.org/examples/pharmcat.example.report.html) and [example 2](https://pharmcat.clinpgx.org/examples/pharmcat.example2.report.html), plus the summary labels as a separate comparison target. The reviewed reports identify version `v3.4.0-52-g7f731cc8` and data release `2026-12-16-15-25`. The public links may be updated over time.

The [comparison](scripts/compare_published.py) passes only the observed positions and genotypes through the TSV reader. It then compares the output to the published labels. Across the two examples, the four example phenotype labels agree. Three pairs include panel-reference placeholders and have no exact allele comparison. A single CYP2C19 pair shares the label `*2/*2`. These examples offer narrow regression checks. They do not establish accuracy on other inputs, clinical agreement, or reproducibility of a full PharmCAT run.

The all-reference example is a concrete reason to keep the distinction visible. PharmCAT reports CYP2C19 `*38/*38`. The three sites in this demo cannot distinguish that label from other alleles with the same observed bases. [PharmVar](https://www.pharmvar.org/gene/CYP2C19) lists additional defining positions such as rs3758581. The API retains its historical field name `diplotype` for compatibility, but its value is a limited pattern such as `REF/REF`.

## How to evaluate changes

- Reproduce the [audit and test commands](README.md#reproduce-the-checks). Genotype agreement across encodings, expected outcomes and abstentions are separate checks.
- To compare externally, export the synthetic VCFs and run an independently selected, pinned PharmCAT release following its documentation. Preserve the version, configuration, input digests and unmodified outputs. Inspect any preprocessor exclusions or missing-site assumptions.
- The [comparison script](scripts/validate_against_pharmcat.py) consumes a manually reviewed JSON object with `pharmcat_version` and a nonempty `cases` list. Each case needs `sample`, the exact generated VCF `sha256`, and `phenotypes` with both `CYP2C19` and `CYP2C9`. Use a full phenotype label or explicit JSON `null` for each absent call. Run `python scripts/validate_against_pharmcat.py manifest.json`.
- The tool rejects stale or duplicate fixtures. It also rejects a comparison if no gene has calls on both sides. It distinguishes a paired match, a disagreement including one-sided abstention, and two unresolved results. It cannot verify who produced the manifest. Never count two missing results as a match.

No external PharmCAT execution or real-world validation is claimed. Before widening scope, independently verify each marker against a versioned assembly and allele-definition source, add blinded reference cases beyond these controls, and report coverage, disagreement and abstention separately for each gene.
