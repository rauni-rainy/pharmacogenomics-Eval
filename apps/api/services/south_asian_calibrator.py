from dataclasses import dataclass
from services.diplotype_caller import DiplotypeResult

SAS_FREQUENCIES = {
    "CYP2C19": {
        "*2": {"sas": 0.148, "global": 0.154, "note": "Similar to global; rs4244285 A allele"},
        "*3": {"sas": 0.045, "global": 0.014, "note": "Significantly enriched in South/East Asian populations vs European"},
        "*17": {"sas": 0.187, "global": 0.210, "note": "Slightly lower than European populations"}
    },
    "NAT2": {
        # Keyed by phenotype because NAT2 haplotypes don't map to a single allele.
        "slow_acetylator":         {"sas": 0.450, "global": 0.480, "note": "Moderate slow acetylator prevalence; highly relevant given TB burden in South Asia"},
        "intermediate_acetylator": {"sas": 0.350, "global": 0.340, "note": "Intermediate NAT2 acetylation; one functional and one slow-acetylator haplotype"},
        "rapid_acetylator":        {"sas": 0.200, "global": 0.180, "note": "Rapid NAT2 acetylation; two functional haplotypes present"},
    },
    "HLA-B": {
        "*15:02": {"sas": 0.034, "global": 0.004, "note": "8.5x more common in South Asian vs global; FDA recommends testing"}
    },
    "CYP2C9": {
        "*2": {"sas": 0.040, "global": 0.080, "note": "Lower frequency in South Asians compared to Europeans"},
        "*3": {"sas": 0.038, "global": 0.024, "note": "Higher frequency in South Asians; important for warfarin dosing"}
    },
    "VKORC1": {
        # Keyed by phenotype because the sensitivity allele is -1639A and the
        # diplotype string (G/G, G/A, A/A) is not a reliable lookup token.
        "high_warfarin_sensitivity":    {"sas": 0.150, "global": 0.200, "note": "A/A haplotype — low warfarin dose required; common warfarin sensitivity allele"},
        "moderate_warfarin_sensitivity": {"sas": 0.150, "global": 0.200, "note": "G/A haplotype — intermediate warfarin sensitivity"},
        "normal_warfarin_sensitivity":   {"sas": 0.700, "global": 0.600, "note": "G/G haplotype — standard warfarin dose; -1639A allele absent"},
    },
    "TPMT": {
        "*3C": {"sas": 0.015, "global": 0.010, "note": "Most common TPMT deficient allele in South Asians"}
    },
    "SLCO1B1": {
        "*5": {"sas": 0.142, "global": 0.121, "note": "Higher statin myopathy risk allele frequency in SAS vs global"}
    }
}

@dataclass  
class EnrichedDiplotypeResult(DiplotypeResult):
    sas_allele_frequency: float
    global_allele_frequency: float
    frequency_divergence: float  # sas - global, positive = enriched in SAS
    sas_context_note: str
    is_sas_enriched: bool


class SASCalibrator:
    """
    Takes a DiplotypeResult and adds South Asian context:
    - The SAS allele frequency for the user's specific alleles
    - The divergence from global population
    - A plain-language "South Asian context" note
    """
    
    def calibrate(self, result: DiplotypeResult) -> EnrichedDiplotypeResult:
        sas_freq = 0.0
        global_freq = 0.0
        note = "No specific South Asian frequency data available for this diplotype."
        
        # Determine the key allele/phenotype to look up
        gene = result.gene
        lookup_key = None
        
        # Parse diplotype for mutant alleles
        # Usually format is "*1/*2"
        alleles = [a.strip() for a in result.diplotype.replace(" ", "").split("/")]
        mutant_alleles = [a for a in alleles if a != "*1" and a != "Normal"]
        
        if gene == "NAT2":
            # NAT2 haplotypes don't reduce to a single allele token; use
            # the phenotype string as the lookup key directly.
            lookup_key = result.phenotype
        elif gene == "HLA-B" and "hla_b_1502_carrier" in result.phenotype:
            lookup_key = "*15:02"
        elif gene == "VKORC1":
            # Use phenotype as key — diplotype string (G/G, G/A, A/A) is not
            # a reliable token for the SAS_FREQUENCIES dict.
            lookup_key = result.phenotype
        elif mutant_alleles:
            # Standard CYP-style star alleles — take the first mutant allele.
            lookup_key = mutant_alleles[0]
            
        if gene in SAS_FREQUENCIES and lookup_key in SAS_FREQUENCIES[gene]:
            freq_data = SAS_FREQUENCIES[gene][lookup_key]
            sas_freq = freq_data["sas"]
            global_freq = freq_data["global"]
            note = freq_data["note"]
            
        divergence = sas_freq - global_freq
        is_enriched = False
        
        if global_freq > 0:
            # Enriched if SAS frequency is >20% higher than global
            is_enriched = (sas_freq / global_freq) > 1.2
            
        # If no specific variant data was found, but it's a normal function, we can provide a generic note
        if not mutant_alleles and lookup_key is None:
            note = "Normal function diplotype. Frequency varies but generally common across all populations."
            
        return EnrichedDiplotypeResult(
            gene=result.gene,
            diplotype=result.diplotype,
            phenotype=result.phenotype,
            phenotype_display=result.phenotype_display,
            activity_score=result.activity_score,
            confidence=result.confidence,
            missing_variants=result.missing_variants,
            notes=result.notes,
            sas_allele_frequency=sas_freq,
            global_allele_frequency=global_freq,
            frequency_divergence=divergence,
            sas_context_note=note,
            is_sas_enriched=is_enriched
        )
