"""
ancestry_estimator.py
─────────────────────────────────────────────────────────────────────────────
South Asian Ancestry Confidence Estimator for the Prakriti PGx platform.

Algorithm: Log-Likelihood Ratio (LLR) test under Hardy-Weinberg Equilibrium.
This is the same statistical framework used by commercial ancestry services
(e.g., 23andMe, AncestryDNA) and academic tools such as STRUCTURE and ADMIXTURE.

For each Ancestry-Informative Marker (AIM) found in the uploaded file:

  1. Count alt alleles in user genotype:
       0 = homozygous reference (e.g., G/G when alt is A)
       1 = heterozygous         (e.g., G/A)
       2 = homozygous alternate  (e.g., A/A)

  2. Compute HWE probabilities for South Asian (SAS) and European (EUR) pops:
       P(hom-ref  | af) = (1 - af)^2
       P(het      | af) = 2 * af * (1 - af)
       P(hom-alt  | af) = af^2

  3. LLR for this AIM:
       LLR_i = ln P(genotype | SAS_af) - ln P(genotype | EUR_af)
       Positive → evidence for SAS ancestry
       Negative → evidence against SAS (or for EUR)

  4. Aggregate:
       total_LLR = Σ LLR_i  (over all found AIMs)
       normalized = total_LLR / n_found

  5. Convert to probability via sigmoid (scale=3 amplifies biological signal):
       confidence = 1 / (1 + exp(-normalized * 3))

─────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.ancestry_aim import AncestryAim
from services.file_parsers import VariantCall


# ─────────────────────────────────────────────────────────────────────────────
# Data Classes
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class AIMAncestryScore:
    """Per-marker scoring result for one AIM."""
    rsid: str
    found_in_user_data: bool
    user_alt_count: int          # 0, 1, or 2
    sas_af: float
    eur_af: float
    llr: float                   # log-likelihood ratio for this AIM
    direction: str               # "supports_sas" | "supports_eur" | "neutral" | "not_found"
    weight: float                # |sas_af - eur_af| — discriminating power of this marker


@dataclass
class AncestryResult:
    """Full ancestry estimation result returned to callers."""
    sas_confidence: float              # 0.0 → 1.0
    confidence_label: str              # Human-readable tier label
    aims_found: int                    # Number of AIMs present in the uploaded file
    aims_checked: int                  # Total AIMs in our reference database
    total_llr: float                   # Raw aggregate log-likelihood ratio
    top_supporting_aims: list[AIMAncestryScore]  # Top 5 AIMs supporting SAS classification
    calibration_note: str              # Free-text note on calibration quality
    frequency_adjustment: float        # Multiplier for SAS threshold blending (0.7–1.0)


# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────

# Pseudocounts to avoid log(0)
_AF_MIN = 0.001
_AF_MAX = 0.999
_PROB_MIN = 0.001

# Sigmoid scale factor — amplifies signal when normalized LLR is small
_SIGMOID_SCALE = 3.0

# Minimum number of AIMs needed for a statistically meaningful estimate
_MIN_AIMS_FOR_ESTIMATE = 5


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _clamp_af(af: float | None) -> float:
    """Clamp allele frequency to [_AF_MIN, _AF_MAX] for log-safety."""
    if af is None or math.isnan(af):
        return 0.5  # unknown → neutral assumption
    return max(_AF_MIN, min(_AF_MAX, af))


def _hwe_prob(af: float, alt_count: int) -> float:
    """
    Hardy-Weinberg Equilibrium probability of observing `alt_count` alternate
    alleles given population allele frequency `af`.
    """
    if alt_count == 0:
        return (1.0 - af) ** 2
    elif alt_count == 1:
        return 2.0 * af * (1.0 - af)
    else:  # alt_count == 2
        return af ** 2


def _count_alt_alleles(genotype: tuple[str, str], alt: str) -> int:
    """Count occurrences of the alternate allele in a diploid genotype tuple."""
    return sum(1 for allele in genotype if allele == alt)


def _sigmoid(x: float) -> float:
    """Numerically stable sigmoid."""
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    else:
        exp_x = math.exp(x)
        return exp_x / (1.0 + exp_x)


# ─────────────────────────────────────────────────────────────────────────────
# Main Estimator
# ─────────────────────────────────────────────────────────────────────────────

class AncestryEstimator:
    """
    Estimates South Asian ancestry confidence from a set of variant calls.

    Usage:
        estimator = AncestryEstimator()
        result = await estimator.estimate(variants_dict, db_session)

    The estimator caches AIM rows from the database for the lifetime of the
    object. Create a new instance per request in serverless environments to
    prevent stale data.
    """

    def __init__(self) -> None:
        # Populated lazily on first call to estimate()
        self._aims_cache: list[AncestryAim] | None = None

    async def _load_aims(self, db: AsyncSession) -> list[AncestryAim]:
        """
        Load AIMs from the database ordered by discriminating power (Fst DESC).
        Results are cached in-memory for the lifetime of this estimator instance.
        """
        if self._aims_cache is None:
            result = await db.execute(
                select(AncestryAim).order_by(AncestryAim.fst_sas_eur.desc())
            )
            self._aims_cache = result.scalars().all()
        return self._aims_cache

    def _score_aim(
        self,
        aim: AncestryAim,
        variant_call: Optional[VariantCall],
    ) -> AIMAncestryScore:
        """
        Compute the per-AIM log-likelihood ratio score.

        If the AIM is not in the user's file, returns a zero-weight placeholder
        (we do not penalise absence — not every chip covers every marker).
        """
        weight = abs((aim.sas_af or 0.0) - (aim.eur_af or 0.0))

        if variant_call is None:
            return AIMAncestryScore(
                rsid=aim.rsid,
                found_in_user_data=False,
                user_alt_count=0,
                sas_af=aim.sas_af or 0.0,
                eur_af=aim.eur_af or 0.0,
                llr=0.0,
                direction="not_found",
                weight=weight,
            )

        alt_count = _count_alt_alleles(variant_call.genotype, aim.alt)

        sas_af = _clamp_af(aim.sas_af)
        eur_af = _clamp_af(aim.eur_af)

        p_sas = max(_PROB_MIN, _hwe_prob(sas_af, alt_count))
        p_eur = max(_PROB_MIN, _hwe_prob(eur_af, alt_count))

        llr = math.log(p_sas) - math.log(p_eur)

        if llr > 0.1:
            direction = "supports_sas"
        elif llr < -0.1:
            direction = "supports_eur"
        else:
            direction = "neutral"

        return AIMAncestryScore(
            rsid=aim.rsid,
            found_in_user_data=True,
            user_alt_count=alt_count,
            sas_af=aim.sas_af or 0.0,
            eur_af=aim.eur_af or 0.0,
            llr=llr,
            direction=direction,
            weight=weight,
        )

    async def estimate(
        self,
        variants: dict[str, VariantCall],
        db: AsyncSession,
    ) -> AncestryResult:
        """
        Compute South Asian ancestry confidence from uploaded variants.

        Args:
            variants: Mapping of rsid → VariantCall (produced by a FileParser).
            db:       Active async SQLAlchemy session.

        Returns:
            AncestryResult containing the confidence score, label, breakdown,
            and calibration metadata needed by downstream PGx interpretation.
        """
        aims = await self._load_aims(db)
        n_aims_total = len(aims)

        # Score every AIM in our database
        aim_scores: list[AIMAncestryScore] = [
            self._score_aim(aim, variants.get(aim.rsid))
            for aim in aims
        ]

        found_scores = [s for s in aim_scores if s.found_in_user_data]
        n_found = len(found_scores)

        # ── Insufficient data path ────────────────────────────────────────────
        if n_found < _MIN_AIMS_FOR_ESTIMATE:
            return AncestryResult(
                sas_confidence=0.5,
                confidence_label=(
                    f"Insufficient data — only {n_found} of {n_aims_total} "
                    "ancestry markers found in uploaded file"
                ),
                aims_found=n_found,
                aims_checked=n_aims_total,
                total_llr=0.0,
                top_supporting_aims=[],
                calibration_note=(
                    "Ancestry estimation unavailable. "
                    "Pharmacogenomic frequencies will use population-average values."
                ),
                frequency_adjustment=0.7,
            )

        # ── Main LLR calculation ──────────────────────────────────────────────
        total_llr: float = sum(s.llr for s in found_scores)
        normalized_llr: float = total_llr / n_found

        # Sigmoid with amplification (scale=3) to sharpen the confidence curve:
        #   normalized_llr = +1.0  →  confidence ≈ 0.95 (strong SAS signal)
        #   normalized_llr =  0.0  →  confidence  = 0.50 (ambiguous)
        #   normalized_llr = -1.0  →  confidence ≈ 0.05 (strong non-SAS signal)
        confidence: float = _sigmoid(normalized_llr * _SIGMOID_SCALE)

        # ── Confidence label ──────────────────────────────────────────────────
        pct = f"{confidence:.0%}"
        if confidence >= 0.80:
            label = f"High ({pct} South Asian ancestry confidence)"
        elif confidence >= 0.60:
            label = f"Moderate ({pct} South Asian ancestry confidence)"
        else:
            label = f"Low ({pct} — mixed or non-South-Asian ancestry likely)"

        # ── Frequency calibration adjustment ─────────────────────────────────
        # Full SAS-specific calibration at ≥80% confidence; blend toward global
        # frequencies at lower confidence levels. Even at 60% confidence we
        # retain 80% of the SAS calibration (min 0.7 floor).
        frequency_adjustment: float = min(1.0, max(0.7, confidence + 0.2))

        # ── Calibration note ──────────────────────────────────────────────────
        calibration_note = (
            f"Pharmacogenomic frequencies calibrated for South Asian population "
            f"({pct} ancestry confidence, "
            f"{n_found}/{n_aims_total} markers analysed, "
            f"total LLR = {total_llr:+.2f})."
        )

        # ── Top supporting markers ────────────────────────────────────────────
        # Rank by (LLR × discriminating power) to surface the most informative
        # markers that pulled the estimate toward South Asian ancestry.
        top_supporting = sorted(
            (s for s in found_scores if s.direction == "supports_sas"),
            key=lambda s: s.llr * s.weight,
            reverse=True,
        )[:5]

        return AncestryResult(
            sas_confidence=confidence,
            confidence_label=label,
            aims_found=n_found,
            aims_checked=n_aims_total,
            total_llr=total_llr,
            top_supporting_aims=top_supporting,
            calibration_note=calibration_note,
            frequency_adjustment=frequency_adjustment,
        )
