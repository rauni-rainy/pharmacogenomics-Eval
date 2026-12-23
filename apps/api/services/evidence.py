"""Versioned study data. Validate before exposing a release to either API."""
from hashlib import sha256
import json
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt, PositiveInt, model_validator

from services.panel import RESEARCH_SITES


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1,
                              allow_inf_nan=False, strict=True)


class Publication(Record):
    source: str = Field(pattern=r"^PMC[0-9]+$")
    citation: str

    @property
    def url(self):
        return f"https://pmc.ncbi.nlm.nih.gov/articles/{self.source}/"


class Topic(Publication):
    drug: str
    category: str
    scope: str
    markers: list[str] = Field(min_length=1)
    context: str
    limit: str

    @property
    def genes(self):
        return list(dict.fromkeys(RESEARCH_SITES[k].gene for k in self.markers))


class Group(Record):
    id: str
    label: str
    n: PositiveInt


class Measured(Record):
    rsid: str
    allele: str

    @model_validator(mode="after")
    def verify_allele(self):
        if self.rsid not in RESEARCH_SITES or RESEARCH_SITES[self.rsid].alt != self.allele:
            raise ValueError("Unknown or incompatible test allele")
        return self


class Frequency(Measured):
    frequencies: dict[str, Annotated[float, Field(ge=0, le=1)]]


class Counts(Measured):
    # One row per study group, in reference / heterozygous / alternate order.
    counts: list[Annotated[list[NonNegativeInt], Field(min_length=3, max_length=3)]]


class PublishedFrequencies(Publication):
    cohorts: list[Group] = Field(min_length=1)
    rows: list[Frequency] = Field(min_length=1)


class PublishedCounts(Publication):
    groups: list[str] = Field(min_length=1)
    rows: list[Counts] = Field(min_length=1)


def unique(values):
    items = list(values)
    if len(set(items)) != len(items):
        raise ValueError("Duplicate release entries")
    return set(items)


class Catalog(Record):
    release: str
    topics: list[Topic] = Field(min_length=1)
    exac: PublishedFrequencies
    india: PublishedCounts

    @model_validator(mode="after")
    def integrity(self):
        unique(t.drug.casefold() for t in self.topics)
        for topic in self.topics:
            if not unique(topic.markers) <= RESEARCH_SITES.keys():
                raise ValueError("Topic includes an unsupported site")
        unique(r.rsid for r in self.exac.rows)
        unique(r.rsid for r in self.india.rows)
        ids = unique(c.id for c in self.exac.cohorts)
        if any(set(r.frequencies) != ids for r in self.exac.rows):
            raise ValueError("Incomplete frequency row")
        groups = unique(self.india.groups)
        if any(len(r.counts) != len(groups) or any(sum(g) == 0 for g in r.counts)
               for r in self.india.rows):
            raise ValueError("Invalid genotype denominators")
        return self

    def lookup(self, term):
        key = term.strip().casefold()
        return next((t for t in self.topics if t.drug.casefold() == key), None)

    @property
    def digest(self):
        canonical = json.dumps(self.model_dump(), sort_keys=True, separators=(",", ":"))
        return sha256(canonical.encode()).hexdigest()


BUNDLED = Catalog.model_validate_json(
    (Path(__file__).resolve().parents[1] / "data" / "evidence.json").read_bytes()
)
