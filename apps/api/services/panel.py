"""GRCh38 demo, forward strand. Fixture-only coordinates are quarantined."""
from typing import NamedTuple


class Site(NamedTuple):
    gene: str
    chrom: str
    pos: int
    ref: str
    alt: str


PANEL = {
    "rs4244285":  Site("CYP2C19", "10", 94781859, "G", "A"),
    "rs4986893":  Site("CYP2C19", "10", 94780653, "G", "A"),
    "rs12248560": Site("CYP2C19", "10", 94761900, "C", "T"),
    "rs1799853":  Site("CYP2C9", "10", 94942290, "C", "T"),
    "rs1057910":  Site("CYP2C9", "10", 94981296, "A", "C"),
    # Coverage only. These records do not establish a star allele or phenotype.
    "rs1801279": Site("NAT2", "8", 18400194, "G", "A"),
    "rs1041983": Site("NAT2", "8", 18400285, "C", "T"),
    "rs1801280": Site("NAT2", "8", 18400344, "T", "C"),
    "rs1799929": Site("NAT2", "8", 18400484, "C", "T"),
    "rs1799930": Site("NAT2", "8", 18400593, "G", "A"),
    "rs1208":    Site("NAT2", "8", 18400806, "G", "A"),
    "rs1799931": Site("NAT2", "8", 18400860, "G", "A"),
    # Unverified coordinate retained exclusively for the regression fixture.
    "rs2844682": Site("HLA-B", "6", 30978371, "C", "T"),
    "rs1800462": Site("TPMT", "6", 18143724, "C", "G"),
    "rs1142345": Site("TPMT", "6", 18130687, "T", "G"),
    "rs1800460": Site("TPMT", "6", 18138997, "C", "T"),
    "rs4149056": Site("SLCO1B1", "12", 21178615, "T", "C"),
    "rs9923231": Site("VKORC1", "16", 31096368, "C", "T"),
}
FIXTURE_ONLY = frozenset({"rs2844682"})
RESEARCH_SITES = {k: site for k, site in PANEL.items() if k not in FIXTURE_ONLY}
POSITIONS = {(s.chrom, s.pos): key for key, s in PANEL.items()}
GENES = tuple(dict.fromkeys(s.gene for s in PANEL.values()))
BY_GENE = {gene: tuple(k for k, s in PANEL.items() if s.gene == gene) for gene in GENES}
