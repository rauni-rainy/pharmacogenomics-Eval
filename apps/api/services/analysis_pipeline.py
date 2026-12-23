"""Same deterministic evidence pipeline for built-in controls and local files."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from services.diplotype_caller import DiplotypePipeline, SOURCES
from services.file_parsers import FileTypeDetector, VCFParser, TwentyThreeMeParser
from services.panel import PANEL, BY_GENE
from services.llm_interpreter import summarize
from services.samples import SAMPLES, sample_text
from services.evidence import BUNDLED
from services.south_asian_calibrator import comparison_rows

VERSION = "panel-2.0"
LIMITATION = ("Educational examples only. This small panel cannot establish clinical genotypes, "
              "ancestry, treatment response or medication safety.")


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Observation(Schema):
    rsid: str
    position: str
    ref: str
    alt: str
    genotype: str | None
    state: str


class GeneResult(Schema):
    gene: str
    status: Literal["panel_pattern", "indeterminate", "coverage_only"]
    diplotype: str | None
    phenotype: str | None
    explanation: str
    source: str | None
    observations: list[Observation]


class Cohort(Schema):
    id: str
    label: str
    cohort_size: int
    frequency: float = Field(ge=0, le=1)


class Comparison(Schema):
    gene: str
    rsid: str
    allele: str
    label: str
    source: str
    cohorts: list[Cohort]


class Report(Schema):
    status: Literal["complete"] = "complete"
    version: str = VERSION
    title: str
    sample_key: str | None
    file_type: Literal["vcf", "23andme"]
    summary: str
    limitation: str = LIMITATION
    observed: int
    required: int
    gene_results: list[GeneResult]
    comparisons: list[Comparison]


def analyze(path, *, sample_key=None, catalog=BUNDLED):
    file_type = FileTypeDetector().detect(path)
    if file_type not in ("vcf", "23andme"):
        raise ValueError("Expected single-sample VCF or forward-strand TSV")
    parser = VCFParser if file_type == "vcf" else TwentyThreeMeParser
    variants = parser(PANEL).parse(path)
    if not variants and not variants.rejected:
        raise ValueError("No panel observations found")
    genes = []
    for call in DiplotypePipeline().call_all(variants):
        sites = []
        for key in BY_GENE[call.gene]:
            variant, site = variants.get(key), PANEL[key]
            sites.append(Observation(
                rsid=key, position=f"{site.chrom}:{site.pos}", ref=site.ref, alt=site.alt,
                genotype=("/".join(variant.genotype) if variant else None),
                state="observed" if variant else variants.rejected.get(key, "missing"),
            ))
        genes.append(GeneResult(
            gene=call.gene, status=call.status, diplotype=call.diplotype,
            phenotype=call.phenotype_display if call.status == "panel_pattern" else None,
            explanation=call.notes, source=SOURCES.get(call.gene), observations=sites,
        ))
    return Report(
        title=SAMPLES[sample_key][0] if sample_key else "Local panel",
        sample_key=sample_key, file_type=file_type, summary=summarize(genes),
        observed=len(variants), required=len(PANEL), gene_results=genes,
        comparisons=list(comparison_rows(catalog)),
    )


def demo_report(key: str, *, catalog=BUNDLED) -> Report:
    from io import BytesIO
    return analyze(BytesIO(sample_text(key).encode()), sample_key=key, catalog=catalog)
