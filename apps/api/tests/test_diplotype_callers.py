"""Independent expected outcomes for the limited supported example patterns."""
from io import BytesIO

import pytest

from services.diplotype_caller import assess
from services.file_parsers import VCFParser, TwentyThreeMeParser
from services.panel import PANEL
from services.samples import sample_text


def panel(changes, style="vcf"):
    rows = sample_text("reference", style).splitlines()
    for index, row in enumerate(rows):
        if row.startswith("#"):
            continue
        parts = row.split("\t")
        if style == "vcf":
            parts[-1] = changes.get(parts[2], "0/0")
        else:
            k = parts[0]
            parts[-1] = "".join([PANEL[k].ref, PANEL[k].alt][int(i)]
                                for i in changes.get(k, "0/0").split("/"))
        rows[index] = "\t".join(parts)
    parser = VCFParser if style == "vcf" else TwentyThreeMeParser
    return parser(PANEL).parse(BytesIO(("\n".join(rows) + "\n").encode()))


# CPIC CYP2C19 Table 1 (PMC9287492) and CYP2C9 Table 1 (PMC8080882).
@pytest.mark.parametrize("gene,changes,pattern,label", [
    ("CYP2C19", {}, "REF/REF", "normal"),
    ("CYP2C19", {"rs4244285":"0/1"}, "REF/*2", "intermediate"),
    ("CYP2C19", {"rs4244285":"1/1"}, "*2/*2", "poor"),
    ("CYP2C19", {"rs4986893":"0/1"}, "REF/*3", "intermediate"),
    ("CYP2C19", {"rs4986893":"1/1"}, "*3/*3", "poor"),
    ("CYP2C19", {"rs12248560":"0/1"}, "REF/*17", "rapid"),
    ("CYP2C19", {"rs12248560":"1/1"}, "*17/*17", "ultra_rapid"),
    ("CYP2C9", {}, "REF/REF", "normal"),
    ("CYP2C9", {"rs1799853":"0/1"}, "REF/*2", "intermediate"),
    ("CYP2C9", {"rs1799853":"1/1"}, "*2/*2", "intermediate"),
    ("CYP2C9", {"rs1057910":"0/1"}, "REF/*3", "intermediate"),
    ("CYP2C9", {"rs1057910":"1/1"}, "*3/*3", "poor"),
])
def test_published_examples(gene, changes, pattern, label):
    for fmt in ("vcf", "tsv"):
        answer = assess(gene, panel(changes, fmt))
        assert (answer.diplotype, answer.phenotype) == (pattern, label + "_metabolizer")


@pytest.mark.parametrize("gene", ["NAT2", "TPMT", "SLCO1B1", "HLA-B", "VKORC1"])
@pytest.mark.parametrize("gt", ["0/0", "0/1", "1/1"])
def test_unvalidated_genes_only_report_observations(gene, gt):
    result = assess(gene, panel({key: gt for key in PANEL}))
    assert result.status == "coverage_only"
    assert result.diplotype is None and result.phenotype == "not_assessed"


@pytest.mark.parametrize("gt", ["0/0", "0/1", "1/0", "1/1"])
def test_all_18_genotypes_agree_before_interpretation(gt):
    changes = {key: gt for key in PANEL}
    vcf, tsv = panel(changes), panel(changes, "tsv")
    assert len(vcf) == len(tsv) == 18
    for key, site in PANEL.items():
        a,b = vcf[key],tsv[key]
        assert a.genotype == b.genotype == tuple(site.ref if x == "0" else site.alt for x in gt.split("/"))
        assert a.is_homozygous_ref == b.is_homozygous_ref == (gt == "0/0")
        assert a.is_homozygous_alt == b.is_homozygous_alt == (gt == "1/1")
        assert a.is_heterozygous == b.is_heterozygous == (gt in ("0/1", "1/0"))


@pytest.mark.parametrize("changes", [
    {"rs4244285":"1/1","rs4986893":"0/1"},
    {"rs4244285":"0/1","rs12248560":"0/1"},
    {"rs4244285":"./."}, {"rs4244285":"0/."}, {"rs4244285":"1"},
    {"rs4244285":"0/0/1"}, {"rs4244285":"-1/0"},
])
def test_ambiguous_or_unsupported(changes):
    assert assess("CYP2C19", panel(changes)).status == "indeterminate"


def test_missing_is_not_reference():
    assert assess("CYP2C19", {}).status == "indeterminate"
    assert assess("CYP2C19", panel({})).status == "panel_pattern"
