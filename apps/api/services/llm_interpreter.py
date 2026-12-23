"""Local report language. No patient-derived fields are sent to a model.

Keep the previous module boundary, but never derive medication flags or counts
from generative text. A future explainer must preserve the same evidence.
"""


def summarize(genes):
    matched = sum(g.status == "panel_pattern" for g in genes)
    withheld = sum(g.status == "indeterminate" for g in genes)
    coverage = sum(g.status == "coverage_only" for g in genes)
    if matched + withheld + coverage != len(genes):
        raise ValueError("Unknown assessment status")
    return (f"{matched} of {matched + withheld} example patterns resolved. "
            f"{withheld} unresolved. {coverage} genes show coverage only.")
