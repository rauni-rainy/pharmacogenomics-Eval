"""Conservative educational patterns, not comprehensive star-allele assignments."""
from dataclasses import dataclass

from services.panel import PANEL, BY_GENE, GENES

# The marker-to-label step below is a deliberately small demo model. CPIC
# describes the subsequent diplotype-to-phenotype translation, not this parser.
SOURCES = {
    "CYP2C19": "https://pmc.ncbi.nlm.nih.gov/articles/PMC9287492/",
    "CYP2C9": "https://pmc.ncbi.nlm.nih.gov/articles/PMC8080882/",
}
MARKERS = {
    "CYP2C19": {"rs4244285": "*2", "rs4986893": "*3", "rs12248560": "*17"},
    "CYP2C9": {"rs1799853": "*2", "rs1057910": "*3"},
}
# Only one non-reference locus per pattern. Two heterozygous sites cannot
# establish a pair of star alleles without a supported phasing model.
PATTERNS = {
    "CYP2C19": {
        "REF/REF": "normal", "REF/*2": "intermediate", "REF/*3": "intermediate",
        "*2/*2": "poor", "*3/*3": "poor", "REF/*17": "rapid", "*17/*17": "ultra_rapid",
    },
    "CYP2C9": {
        "REF/REF": "normal", "REF/*2": "intermediate", "REF/*3": "intermediate",
        "*2/*2": "intermediate", "*3/*3": "poor",
    },
}
LIMITS = {
    "NAT2": "Counting alternate bases cannot resolve NAT2 haplotypes.",
    "HLA-B": "Synthetic proxy only. Its coordinate has not been independently verified. It cannot establish HLA carrier status.",
    "TPMT": "This panel does not resolve TPMT haplotypes.",
    "SLCO1B1": "A single marker cannot resolve the complete star allele.",
    "VKORC1": "This marker alone does not establish a dose requirement.",
}


@dataclass(frozen=True)
class DiplotypeResult:
    gene: str
    status: str
    notes: str
    missing_variants: tuple[str, ...] = ()
    phenotype: str = "indeterminate"
    diplotype: str | None = None

    @property
    def phenotype_display(self):
        return self.phenotype.replace("ultra_rapid", "ultrarapid").replace("_", " ").title()


def assess(gene, variants):
    missing = tuple(k for k in BY_GENE[gene] if k not in variants)
    if gene in LIMITS:
        return DiplotypeResult(gene, "coverage_only", LIMITS[gene], missing, "not_assessed")
    if missing:
        return DiplotypeResult(gene, "indeterminate", "Required observations are unavailable.", missing)
    alleles = []
    for key, label in MARKERS[gene].items():
        site, call = PANEL[key], variants[key]
        if ((call.rsid, call.chromosome, call.position, call.reference_allele, call.alternate_allele)
                != (key, site.chrom, site.pos, site.ref, site.alt) or len(call.genotype) != 2
                or not set(call.genotype) <= {site.ref, site.alt}):
            return DiplotypeResult(gene, "indeterminate", "Observation does not match the reference panel.")
        alleles.extend([label] * call.genotype.count(site.alt))
    if len(set(alleles)) > 1:
        return DiplotypeResult(gene, "indeterminate", "Multiple changed sites require haplotype resolution.")
    diplotype = "/".join(["REF"] * (2 - len(alleles)) + alleles)
    phenotype = PATTERNS[gene][diplotype] + "_metabolizer"
    return DiplotypeResult(
        gene, "panel_pattern",
        "Example only. REF denotes reference bases at the tested sites. Other alleles and structural changes remain unresolved.",
        phenotype=phenotype, diplotype=diplotype,
    )


class CYP2C19Caller:
    def call(self, variants):
        return assess("CYP2C19", variants)


class CYP2C9Caller:
    def call(self, variants):
        return assess("CYP2C9", variants)


class DiplotypePipeline:
    def call_all(self, variants):
        return [assess(gene, variants) for gene in GENES]
