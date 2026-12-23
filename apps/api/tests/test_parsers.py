from io import BytesIO

import pytest
from services.file_parsers import VCFParser, TwentyThreeMeParser
from services.panel import PANEL
from services.samples import sample_text
from services.analysis_pipeline import analyze


def blob(contents):
    return BytesIO(contents.encode())


@pytest.mark.parametrize("old,new", [
    ("GRCh38","GRCh37"), ("##reference=GRCh38",""), ("94781859","94781000"),
    ("SYNTHETIC\n","S1\tS2\n"), ("rs4244285","rs49999999"),
])
def test_reject_identity_mismatch(old,new):
    with pytest.raises(ValueError):
        VCFParser(PANEL).parse(blob(sample_text("complete").replace(old,new)))


@pytest.mark.parametrize("old,new,reason", [
    ("G\tA\t50", "G\tC\t50", "incompatible_allele"),
    ("G\tA\t50", "G\tA,T\t50", "incompatible_allele"),
    ("PASS", "LowQual", "quality_not_passed"),
    ("GT\t0/1", "GT:FT\t0/1:LowQual", "quality_not_passed"),
    ("GT\t0/1", "GT\t./.", "no_call"),
])
def test_failed_record_has_reason(old,new,reason):
    result = analyze(blob(sample_text("complete").replace(old,new)))
    assert result.gene_results[0].status == "indeterminate"
    assert result.gene_results[0].observations[0].state == reason


def test_duplicates_after_all_targets_are_rejected():
    v = sample_text("reference")
    with pytest.raises(ValueError, match="Duplicate"):
        VCFParser(PANEL).parse(blob(v+v.splitlines()[-1]+"\n"))


@pytest.mark.parametrize("meta",["GRCh37, forward strand","GRCh38, minus strand","GRCh38",""])
def test_tsv_requires_explicit_convention(meta):
    with pytest.raises(ValueError):
        TwentyThreeMeParser(PANEL).parse(blob(
            sample_text("complete","tsv").replace("GRCh38, forward strand",meta)))


def test_unresolved_input_never_becomes_reference():
    text = sample_text("reference","tsv").replace("94781859\tGG","94781859\t--")
    result = analyze(blob(text))
    assert result.gene_results[0].status == "indeterminate"
    assert result.gene_results[0].observations[0].state == "no_call"

def test_grch38_reference_direction():
    # rs1208 is reported against different references in older sources.
    # This synthetic observation follows the forward GRCh38 direction.
    tsv = "# GRCh38, forward strand\nrs1208\t8\t18400806\tGG\n"
    result = TwentyThreeMeParser(PANEL).parse(blob(tsv))
    assert result["rs1208"].is_homozygous_ref
    assert result["rs1208"].alternate_allele == "A"


@pytest.mark.parametrize("meta", [
    "GRCh38, not forward strand", "GRCh38, forward strand or reverse",
    "GRCh38, forward strand\n# GRCh37", "GRCh38, forward strand\n# GRCh38, forward strand",
])
def test_contradictory_text_metadata(meta):
    text = sample_text("reference", "tsv").replace("GRCh38, forward strand", meta)
    with pytest.raises(ValueError):
        analyze(blob(text))


def test_vcf_multiple_assemblies():
    with pytest.raises(ValueError, match="Duplicate assembly"):
        analyze(blob(sample_text("complete").replace("GRCh38", "GRCh38\n##reference=GRCh37")))


def test_compression_and_line_limits(monkeypatch):
    import gzip
    from services import file_parsers

    data = sample_text("complete").encode()
    with pytest.raises(ValueError):
        analyze(BytesIO(gzip.compress(data)[:-5]))
    monkeypatch.setattr(file_parsers, "MAX_EXPANDED", len(data) - 1)
    with pytest.raises(ValueError, match="too large"):
        analyze(BytesIO(gzip.compress(data)))
    monkeypatch.setattr(file_parsers, "MAX_LINE", 32)
    with pytest.raises(ValueError, match="too large"):
        analyze(BytesIO(data))


def test_phased_input_keeps_observed_bases_and_does_not_resolve_haplotypes():
    text = sample_text("ambiguous").replace("0/1", "1|0")
    variant = VCFParser(PANEL).parse(blob(text))["rs4244285"]
    assert (variant.raw_genotype_string, variant.genotype) == ("1|0", ("A", "G"))
    assert analyze(blob(text)).gene_results[0].status == "indeterminate"
