# Clinical Methodology

This document outlines the bioinformatics, statistical, and algorithmic principles underlying Prakriti's pharmacogenomics analysis.

## Ancestry Estimation Methodology
Prakriti uses an Ancestry Informative Marker (AIM) approach to ensure that the South Asian calibration is scientifically appropriate for the uploaded genome. 
- **High-Fst Markers:** The pipeline checks against ~18 SNPs (e.g., `rs2814778` in DARC, `rs1426654` in SLC24A5, `rs16891982` in SLC45A2) known to have dramatically differing allele frequencies between South Asian (SAS), European (EUR), and African (AFR) populations.
- **Likelihood Ratio Approach:** For each AIM found in the user's data, we calculate the probability of observing the genotype under the allele frequencies of SAS, EUR, and AFR populations. We assume Hardy-Weinberg equilibrium ($p^2$, $2pq$, $q^2$).
- **Confidence Scoring:** The log-likelihoods are summed across all discovered AIMs. A softmax function converts these log-likelihoods into a 0.0–1.0 confidence score.

## Diplotype Calling Algorithms

### CYP2C19 Phenotype Determination
CYP2C19 handles the metabolism of major drugs like clopidogrel and escitalopram. The caller isolates the key star alleles (`*2`, `*3`, `*17`).
- **Activity Scores:** Default wild-type (`*1`) is scored at 1.0. Loss of function alleles (`*2` `rs4244285 A`, `*3` `rs4986893 A`) are scored 0.0. Increased function (`*17` `rs12248560 C`) is scored 1.0.
- **Mapping:** 
  - Score 0.0 (`*2/*2`, `*2/*3`) → Poor Metabolizer
  - Score 1.0 (`*1/*2`, `*1/*3`) → Intermediate Metabolizer
  - Score 2.0 (`*1/*1`) → Normal Metabolizer
  - Score 2.5 (`*1/*17`) → Rapid Metabolizer
  - Score 3.0 (`*17/*17`) → Ultra-Rapid Metabolizer

### NAT2 Acetylator Status (Haplotype Logic)
NAT2 is highly complex and is estimated via 7 proxy SNPs (`rs1801279`, `rs1041983`, `rs1801280`, `rs1799929`, `rs1799930`, `rs1208`, `rs1799931`).
- The presence of the alternate allele at any of these loci generally indicates a "slow" haplotype.
- **Assignment:** We sum the mutant alleles. 0 mutants → Rapid Acetylator (`*4/*4`). 1 mutant → Intermediate. 2+ mutants → Slow Acetylator. 
- **Clinical Implication:** Extremely relevant for Isoniazid (Tuberculosis) dosing in endemic South Asian regions.

### HLA-B*15:02 Proxy Estimation
Direct sequencing of the HLA region is the gold standard but impossible via standard microarray (23andMe) or basic VCFs. 
- **Proxy Marker:** We utilize `rs2844682` (C>T) as the best available proxy marker for the HLA-B*15:02 allele.
- **Limitation:** This is a strong proxy but not a definitive diagnostic. A positive result (carrier) strictly mandates further high-resolution HLA typing prior to carbamazepine prescription.

## Limitations of Analysis
1. **VCF Completeness:** 23andMe and AncestryDNA microarrays do not cover the whole exome. If an SNP is missing from the file, the engine safely defaults to the `*1` (Normal) wild-type, which may result in false negatives.
2. **Copy Number Variants (CNVs):** Genes like `CYP2D6` are heavily influenced by gene duplication or deletion. Standard VCFs and CSVs cannot reliably detect CNVs. The pipeline calls SNPs but notes this limitation in its output.
3. **Phasing:** When two heterozygous variants are found, the algorithm assumes they are in trans (on opposite chromosomes) for conservative diplotype calling, though true phase cannot be determined from unphased VCFs.

## References
1. **CPIC Guidelines:** Clinical Pharmacogenetics Implementation Consortium. (cpicpgx.org)
2. **PharmGKB:** Pharmacogenomics Knowledge Base. (pharmgkb.org)
3. **gnomAD:** Karczewski, K. J., et al. (2020). The mutational constraint spectrum quantified from variation in 141,456 humans. *Nature*.
4. **IndiGen:** Jain, A., et al. (2021). The IndiGen project: landscape of genetic variations in Indian populations. *Nucleic Acids Research*.
