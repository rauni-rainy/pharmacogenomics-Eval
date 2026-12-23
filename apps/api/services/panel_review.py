"""Join an assay inventory with accepted sample calls and study observations.

An assay identifier never supplies a genotype. Omitting an observed position
can only remove a limited pattern, never change one into a different pattern.
"""
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from services.panel import RESEARCH_SITES
from services.south_asian_calibrator import comparison_rows, genotype_rows


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    drug: str = Field(min_length=1, max_length=80)
    session_id: str | None = Field(default=None, min_length=1, max_length=64)
    markers: list[Annotated[str, Field(pattern=r"^rs[1-9][0-9]{0,14}$")]] | None = Field(
        default=None, max_length=10000
    )


def review(catalog, topic, markers, report):
    # None requests the full study set. An explicit empty list covers nothing.
    requested = set(topic.markers if markers is None else markers)
    target = set(topic.markers)
    source = {g.gene: g for g in report.gene_results} if report else {}
    calls = {o.rsid: o for g in source.values() for o in g.observations}
    contextual = {r["rsid"]: r for r in comparison_rows(catalog)}
    sites = []
    unavailable = []
    for key in topic.markers:
        site = RESEARCH_SITES[key]
        obs = calls.get(key)
        if key not in requested:
            state = "excluded"
        elif report is None:
            state = "inventory_only"
        elif obs is None:
            state = "missing"
        else:
            state = obs.state
        if state != "observed":
            unavailable.append(key)
        sites.append(dict(
            rsid=key, gene=site.gene, ref=site.ref, alt=site.alt,
            position=f"{site.chrom}:{site.pos}", state=state,
            genotype=obs.genotype if state == "observed" else None,
            comparison=contextual.get(key), groups=genotype_rows(catalog.india, key),
        ))
    resolved = []
    for gene in topic.genes:
        result = source.get(gene)
        if result and result.status == "panel_pattern" and all(
            obs.rsid in requested and obs.rsid in target and obs.state == "observed"
            for obs in result.observations
        ):
            resolved.append(dict(gene=gene, pattern=result.diplotype, phenotype=result.phenotype))
    if report is None:
        status = "inventory_only"
    elif unavailable:
        status = "incomplete"
    elif any(source[g].status == "indeterminate" for g in topic.genes):
        status = "unresolved"
    elif len(resolved) == len(topic.genes):
        status = "example_pattern"
    else:
        status = "coverage_only"
    return dict(
        release=catalog.release, digest=catalog.digest, drug=topic.drug, scope=topic.scope,
        context=topic.context, limit=topic.limit, source=topic.url, citation=topic.citation,
        group_source=catalog.india.url, group_citation=catalog.india.citation,
        sample=report.title if report else None, status=status,
        included=len(target & requested), total=len(target),
        observed=len(target) - len(unavailable) if report else None,
        outside_topic=len(requested - target), duplicates=0 if markers is None else len(markers)-len(requested),
        sites=sites, patterns=resolved if status == "example_pattern" else [],
        warning="Research comparison only. No dose, treatment response or medication safety assessment.",
    )
