"""Bounded single-sample demo readers. Reject unsupported builds and uncertain identity."""
import gzip
from contextlib import nullcontext
from io import BytesIO
import re
import zlib
from dataclasses import dataclass
from pathlib import Path

from services.panel import PANEL, POSITIONS

MAX_EXPANDED = 256 * 1024 * 1024
MAX_LINE = 1024 * 1024


@dataclass(frozen=True)
class VariantCall:
    rsid: str
    chromosome: str
    position: int
    reference_allele: str
    alternate_allele: str
    genotype: tuple[str, str]
    raw_genotype_string: str

    @property
    def is_homozygous_alt(self):
        return self.genotype == (self.alternate_allele,) * 2

    @property
    def is_homozygous_ref(self):
        return self.genotype == (self.reference_allele,) * 2

    @property
    def is_heterozygous(self):
        return self.genotype[0] != self.genotype[1]


class Observations(dict[str, VariantCall]):
    """Missing records are distinct from observed reference genotypes."""
    def __init__(self):
        super().__init__()
        self.rejected: dict[str, str] = {}

    def record(self, key, bases, raw, reason=None):
        if key in self or key in self.rejected:
            raise ValueError(f"Duplicate record for {key}")
        s = PANEL[key]
        if reason:
            self.rejected[key] = reason
        elif len(bases) != 2 or not set(bases) <= {s.ref, s.alt}:
            self.rejected[key] = "incompatible_allele"
        else:
            self[key] = VariantCall(key, s.chrom, s.pos, s.ref, s.alt, tuple(bases), raw)


def _lines(path):
    try:
        source = isinstance(path, BytesIO)
        with (nullcontext(path) if source else Path(path).open("rb")) as raw:
            raw.seek(0)
            gz = raw.read(2) == b"\x1f\x8b"
            raw.seek(0)
            with (gzip.GzipFile(fileobj=raw) if gz else nullcontext(raw)) as fh:
                total = 0
                while line := fh.readline(MAX_LINE + 1):
                    total += len(line)
                    if total > MAX_EXPANDED or len(line) > MAX_LINE:
                        raise ValueError("Expanded input or line is too large")
                    yield line.decode("utf-8").rstrip("\r\n")
    except (gzip.BadGzipFile, EOFError, UnicodeError, zlib.error) as exc:
        raise ValueError("Invalid gzip or UTF-8 input") from exc


class FileTypeDetector:
    def detect(self, file_path):
        for line in _lines(file_path):
            if line.startswith("##fileformat=VCF"):
                return "vcf"
            if line.startswith("#") and ("23andMe" in line or "rsid\t" in line):
                return "23andme"
            if line and not line.startswith("#"):
                return "23andme" if len(line.split("\t")) == 4 else "unknown"
        return "unknown"


class _Parser:
    def __init__(self, pgx_rsids, pgx_positions=None):
        self.targets = set(pgx_rsids).intersection(PANEL)
        # A database supplied by the caller cannot override panel identity.
        self.positions = {p: k for p, k in POSITIONS.items() if k in self.targets}

    def validate_file(self, file_path):
        try:
            self.parse(file_path)
        except (ValueError, OSError) as exc:
            return False, str(exc)
        return True, ""

    def match(self, chrom, pos, rsid):
        loc = (chrom.removeprefix("chr"), int(pos))
        key = self.positions.get(loc)
        if rsid in self.targets and key != rsid:
            raise ValueError(f"Position mismatch for {rsid}")
        if key and rsid not in (key, "."):
            raise ValueError(f"ID mismatch at {key}")
        return key


class VCFParser(_Parser):
    def parse(self, file_path):
        result = Observations()
        lines = _lines(file_path)
        if not re.fullmatch(r"##fileformat=VCFv4\.\d+", next(lines, "")):
            raise ValueError("Expected a VCF v4 header")
        build = header = False
        for line in lines:
            if not line:
                continue
            if line.startswith("#"):
                if header:
                    raise ValueError("Unexpected header in data")
                if line.startswith("##reference="):
                    if build:
                        raise ValueError("Duplicate assembly declaration")
                    if line.split("=", 1)[1] not in ("GRCh38", "hg38"):
                        raise ValueError("Only GRCh38 is supported")
                    build = True
                if line.startswith("#CHROM"):
                    cols = line.split("\t")
                    if (len(cols) != 10 or not cols[9].strip() or
                            cols[:9] != "#CHROM POS ID REF ALT QUAL FILTER INFO FORMAT".split()):
                        raise ValueError("Expected exactly one named VCF sample")
                    header = True
                continue
            if not header or not build:
                raise ValueError("Missing sample header or explicit GRCh38 reference")
            cols = line.split("\t")
            if len(cols) != 10:
                raise ValueError("Invalid single-sample VCF record")
            chrom, pos, rsid, ref, alt, _, quality, _, fmt, sample = cols
            key = self.match(chrom, pos, rsid)
            if key is None:
                continue
            site = PANEL[key]
            names, values = fmt.split(":"), sample.split(":")
            if len(set(names)) != len(names) or len(values) > len(names) or ("GT" in names and names[0] != "GT"):
                raise ValueError("Invalid FORMAT fields")
            fields = dict(zip(names, values))
            gt = fields.get("GT", ".")
            if (ref, alt) != (site.ref, site.alt):
                result.record(key, (), gt, "incompatible_allele")
            elif quality != "PASS" or ("FT" in names and fields.get("FT") != "PASS"):
                result.record(key, (), gt, "quality_not_passed")
            elif not re.fullmatch(r"[01][/|][01]", gt):
                result.record(key, (), gt, "no_call" if "." in gt else "unsupported_genotype")
            else:
                result.record(key, [(ref, alt)[int(i)] for i in (gt[0], gt[2])], gt)
        if not header or not build:
            raise ValueError("Missing sample header or explicit GRCh38 reference")
        return result


class TwentyThreeMeParser(_Parser):
    """Only the documented forward-strand GRCh38 text subset is supported."""
    def parse(self, file_path):
        result = Observations()
        declared = started = False
        for line in _lines(file_path):
            if not line:
                continue
            if line.startswith("#"):
                if started:
                    raise ValueError("Unexpected header in data")
                # This subset has one exact metadata line. Do not infer strand
                # or assembly from free-form comments or contradictory headers.
                desc = line[1:].strip().lower()
                if desc == "grch38, forward strand":
                    if declared:
                        raise ValueError("Duplicate assembly declaration")
                    declared = True
                elif re.search(r"grch|hg\d|build|strand|assembly|reference|orientation|forward|reverse|minus|plus", desc):
                    raise ValueError("Unrecognized assembly or strand declaration")
                continue
            if not declared:
                raise ValueError("Explicit GRCh38 and forward strand required")
            started = True
            cols = line.split("\t")
            if len(cols) != 4:
                raise ValueError("Expected four tab-separated columns")
            rsid, chrom, pos, gt = cols
            key = self.match(chrom, pos, rsid)
            if key:
                result.record(key, gt.upper(), gt, "no_call" if gt in ("--", "..") else None)
        if not started:
            raise ValueError("No text records")
        return result
