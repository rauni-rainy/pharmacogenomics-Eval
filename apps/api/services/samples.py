"""Fully synthetic controls. No files, database or environment variables needed."""
from services.panel import PANEL

SAMPLES = {
    "complete": ("Complete panel", "Both example patterns have all required observations."),
    "missing": ("Missing site", "Same input with one CYP2C19 observation removed."),
    "ambiguous": ("Unresolved phase", "Two changed CYP2C19 sites cannot be assigned here."),
    "reference": ("Reference panel", "All 18 sites explicitly match the reference alleles."),
}


def sample_text(key: str, fmt: str = "vcf") -> str:
    if key not in SAMPLES or fmt not in ("vcf", "tsv"):
        raise ValueError("Unknown demo input")
    lines = ([
        "##fileformat=VCFv4.2", "##reference=GRCh38", "##source=Prakriti_Synthetic_v2",
        '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">',
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tSYNTHETIC",
    ] if fmt == "vcf" else [
        "# Synthetic 23andMe-style example", "# GRCh38, forward strand",
        "# rsid\tchromosome\tposition\tgenotype",
    ])
    changes = {} if key == "reference" else {"rs4244285": "0/1", "rs1799853": "1/1"}
    if key == "ambiguous":
        changes["rs4986893"] = "0/1"
    for rsid, s in sorted(PANEL.items(), key=lambda pair: (int(pair[1].chrom), pair[1].pos)):
        if key == "missing" and rsid == "rs4986893":
            continue
        gt = changes.get(rsid, "0/0")
        if fmt == "vcf":
            lines.append(f"{s.chrom}\t{s.pos}\t{rsid}\t{s.ref}\t{s.alt}\t50\tPASS\t.\tGT\t{gt}")
        else:
            bases = "".join([s.ref, s.alt][int(i)] for i in gt.split("/"))
            lines.append(f"{rsid}\t{s.chrom}\t{s.pos}\t{bases}")
    return "\n".join(lines) + "\n"
