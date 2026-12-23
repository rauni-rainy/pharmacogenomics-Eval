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

All listed sites for a gene must be observed. At most one distinct site may have alternate bases. If these conditions fail, the result is `indeterminate` with no diplotype or phenotype in the API. If they pass, each copy of the altered marker contributes its example label. Each remaining copy is shown as `*1` by convention within this fixture. A reference pattern only describes the tested bases. Other alleles can yield the same observations.

| Gene | Example marker labels | Required evidence |
|---|---|---|
| CYP2C19 | rs4244285 A → `*2`, rs4986893 A → `*3`, rs12248560 T → `*17` | 3 accepted sites |
| CYP2C9 | rs1799853 T → `*2`, rs1057910 C → `*3` | 2 accepted sites |

The following lookup represents 12 examples in [the matcher](apps/api/services/diplotype_caller.py). The source tables support translating a known diplotype. They do not validate Prakriti's inference from a few markers.

| Example phenotype | CYP2C19 | CYP2C9 |
|---|---|---|
| Normal | `*1/*1` | `*1/*1` |
| Intermediate | `*1/*2`, `*1/*3` | `*1/*2`, `*1/*3`, `*2/*2` |
| Poor | `*2/*2`, `*3/*3` | `*3/*3` |
| Rapid | `*1/*17` | No example |
| Ultrarapid | `*17/*17` | No example |

References include [CPIC CYP2C19 and clopidogrel, 2022, Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC9287492/) and [CPIC CYP2C9 and NSAIDs, 2020, Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC8080882/). The CYP2C9 table explicitly revises `*2/*2` to intermediate. This project deliberately withholds combinations involving more than one changed site even when phase separators are present.

### Coverage-only records

NAT2 and TPMT lack haplotype resolution here. SLCO1B1 and VKORC1 each have one observed site. None of these genes receive phenotype or dose labels. The HLA-B row is a **synthetic placeholder** inherited from the audit fixture. The GRCh38 placement of rs2844682 has not been independently established here. Its presence counts toward fixture completeness only. No carrier result is produced. [NCBI Medical Genetics Summaries](https://www.ncbi.nlm.nih.gov/books/NBK385287/) describes limitations of these HLA proxies.

The [PharmCAT example report](https://pharmcat.clinpgx.org/examples/pharmcat.example2.report.html) provides coordinate and reference-base checks, including the forward G at NAT2 rs1208. Two additional NAT2 positions, rs1041983 and rs1799929, can be checked in [Scientific Reports, page 8](https://www.nature.com/articles/s41598-025-22941-z.pdf#page=8). These spot checks do not constitute an independently curated allele-definition release. See also the [PharmCAT input requirements](https://pharmcat.clinpgx.org/using/VCF-Requirements/).

## What the cohort comparison measures

[Table 1 of the published study](https://pmc.ncbi.nlm.nih.gov/articles/PMC6200732/) reports a set of ExAC comparison cohorts. Prakriti uses three of those columns, independently of the selected sample. Matching is by marker and test allele. Positions from that frequency table are not used to establish GRCh38 coordinates.

| Test allele | South Asian (8,256) | Non-Finnish European (33,370) | East Asian (4,327) |
|---|---:|---:|---:|
| rs4244285 A | 0.34 | 0.15 | 0.31 |
| rs4986893 A | 0.004 | 0.000 | 0.07 |
| rs1799853 T | 0.05 | 0.13 | 0.00035 |

Values are published frequencies expressed as fractions. Study-level cohort sizes do not provide site-specific allele denominators. A rounded zero cannot establish absence. The display does not infer counts, calculate a personal percentile, assign ancestry, or adjust a pattern based on the cohort. This is a historical comparison with selected cohorts, not a representative sample of every South Asian population.

## How to evaluate changes

- Reproduce the [audit and test commands](README.md#reproduce-the-checks). Genotype agreement across encodings, expected outcomes and abstentions are separate checks.
- To compare externally, export the synthetic VCFs and run an independently selected, pinned PharmCAT release following its documentation. Preserve the version, configuration, input digests and unmodified outputs. Inspect any preprocessor exclusions or missing-site assumptions.
- The [comparison script](scripts/validate_against_pharmcat.py) consumes a manually reviewed JSON object with `pharmcat_version` and a nonempty `cases` list. Each case needs `sample`, the exact generated VCF `sha256`, and `phenotypes` with both `CYP2C19` and `CYP2C9`. Use a full phenotype label or explicit JSON `null` for each absent call. Run `python scripts/validate_against_pharmcat.py manifest.json`.
- The tool rejects stale or duplicate fixtures. It also rejects a comparison if no gene has calls on both sides. It distinguishes a paired match, a disagreement including one-sided abstention, and two unresolved results. It cannot verify who produced the manifest. Never count two missing results as a match.

No external PharmCAT execution or real-world validation is claimed. Before widening scope, independently verify each marker against a versioned assembly and allele-definition source, add blinded reference cases beyond these controls, and report coverage, disagreement and abstention separately for each gene.
