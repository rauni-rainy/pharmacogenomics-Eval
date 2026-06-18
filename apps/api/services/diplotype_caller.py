from dataclasses import dataclass
from typing import Dict, List, Optional
from services.file_parsers import VariantCall

@dataclass
class DiplotypeResult:
    gene: str
    diplotype: str          # e.g., "*1/*2" or "*2/*2"
    phenotype: str          # e.g., "poor_metabolizer", "intermediate_metabolizer"  
    phenotype_display: str  # Human-readable: "Poor Metabolizer"
    activity_score: float   # 0.0 = no function, 1.0 = normal, 2.0 = ultra-rapid (often summed over 2 alleles)
    confidence: str         # "high", "medium", "low"
    missing_variants: List[str]  # rsIDs we expected but didn't find in the file
    notes: str              # Any special notes


class CYP2C19Caller:
    """
    Calls CYP2C19 diplotype from variants dict.
    
    Key alleles:
    *1  = rs4244285 (ref), rs4986893 (ref), rs12248560 (ref) → normal function
    *2  = rs4244285 A allele → no function (loss-of-function SNP)
    *3  = rs4986893 A allele → no function
    *17 = rs12248560 C allele → increased function (gain-of-function)
    
    Phenotype mapping (by activity score):
    Poor Metabolizer: score 0.0 (*2/*2, *2/*3, *3/*3)
    Intermediate: score 1.0 (*1/*2, *1/*3)
    Normal: score 2.0 (*1/*1)
    Rapid: score 2.5 (*1/*17)
    Ultra-Rapid: score 3.0 (*17/*17)
    """
    def call(self, variants: Dict[str, VariantCall]) -> Optional[DiplotypeResult]:
        expected = ["rs4244285", "rs4986893", "rs12248560"]
        missing = [rsid for rsid in expected if rsid not in variants]
        
        if len(missing) == len(expected):
            return None

                
        alleles = []
        if "rs4244285" in variants:
            vc = variants["rs4244285"]
            if vc.is_homozygous_alt: alleles.extend(["*2", "*2"])
            elif vc.is_heterozygous: alleles.append("*2")
        if "rs4986893" in variants:
            vc = variants["rs4986893"]
            if vc.is_homozygous_alt: alleles.extend(["*3", "*3"])
            elif vc.is_heterozygous: alleles.append("*3")
        if "rs12248560" in variants:
            vc = variants["rs12248560"]
            if vc.is_homozygous_alt: alleles.extend(["*17", "*17"])
            elif vc.is_heterozygous: alleles.append("*17")
            
        while len(alleles) < 2:
            alleles.append("*1")
            
        if len(alleles) > 2:
            alleles = alleles[:2] # simplified conflict resolution
            
        diplotype = f"{alleles[0]}/{alleles[1]}"
        
        has_increased = "*17" in alleles
        has_no_func = "*2" in alleles or "*3" in alleles
        
        if alleles.count("*17") == 2:
            phenotype, phenotype_display, score = "ultra_rapid_metabolizer", "Ultra-Rapid Metabolizer", 3.0
        elif "*17" in alleles and "*1" in alleles:
            phenotype, phenotype_display, score = "rapid_metabolizer", "Rapid Metabolizer", 2.5
        elif alleles.count("*1") == 2:
            phenotype, phenotype_display, score = "normal_metabolizer", "Normal Metabolizer", 2.0
        elif ("*1" in alleles and has_no_func) or ("*17" in alleles and has_no_func):
            phenotype, phenotype_display, score = "intermediate_metabolizer", "Intermediate Metabolizer", 1.0
        else:
            phenotype, phenotype_display, score = "poor_metabolizer", "Poor Metabolizer", 0.0
            
        return DiplotypeResult(
            gene="CYP2C19",
            diplotype=diplotype,
            phenotype=phenotype,
            phenotype_display=phenotype_display,
            activity_score=score,
            confidence="high" if not missing else "low",
            missing_variants=missing,
            notes="CYP2C19 metabolizes many drugs including clopidogrel, escitalopram, and omeprazole."
        )


class NAT2Caller:
    """
    NAT2 acetylator status caller.
    NAT2 uses haplotype-based calling from 7 SNPs.
    
    Slow acetylator haplotypes contain one or more of these SNPs.
    """
    def call(self, variants: Dict[str, VariantCall]) -> Optional[DiplotypeResult]:
        snps = ["rs1801279", "rs1041983", "rs1801280", "rs1799929", "rs1799930", "rs1208", "rs1799931"]
        missing = [s for s in snps if s not in variants]
        
        if len(missing) == len(snps):
            return None
        
        mutant_count = 0
        for s in snps:
            if s in variants:
                vc = variants[s]
                if vc.is_homozygous_alt:
                    mutant_count += 2
                elif vc.is_heterozygous:
                    mutant_count += 1
                    
        if mutant_count == 0:
            diplotype, phenotype, phenotype_display = "*4/*4", "rapid_acetylator", "Rapid Acetylator"
        elif mutant_count == 1:
            # Use standard star-allele notation so the SAS calibrator can parse
            # alleles by splitting on "/" — free-text parentheses would break it.
            diplotype, phenotype, phenotype_display = "*4/*5", "intermediate_acetylator", "Intermediate Acetylator"
        else:
            diplotype, phenotype, phenotype_display = "*5/*5", "slow_acetylator", "Slow Acetylator"
            
        notes = "Slow acetylator status is especially clinically relevant for isoniazid (TB treatment) in South Asian populations where TB is endemic."
        
        return DiplotypeResult(
            gene="NAT2",
            diplotype=diplotype,
            phenotype=phenotype,
            phenotype_display=phenotype_display,
            activity_score=float(max(2 - mutant_count, 0)),
            confidence="low" if len(missing) > 3 else "high",
            missing_variants=missing,
            notes=notes
        )


class HLABCaller:
    """
    HLA-B*15:02 presence detector.
    Uses rs2844682 as the primary proxy marker.
    """
    def call(self, variants: Dict[str, VariantCall]) -> Optional[DiplotypeResult]:
        rsid = "rs2844682"
        missing = [rsid] if rsid not in variants else []
        
        if len(missing) == 1:
            return None
        
        carrier = False
        if rsid in variants:
            vc = variants[rsid]
            if vc.is_heterozygous or vc.is_homozygous_alt:
                carrier = True
                
        if carrier:
            phenotype, phenotype_display, diplotype = "hla_b_1502_carrier", "HLA-B*15:02 Carrier", "Positive"
        else:
            phenotype, phenotype_display, diplotype = "hla_b_1502_non_carrier", "HLA-B*15:02 Non-Carrier", "Negative"
            
        notes = "Special note: HLA-B*15:02 association with Stevens-Johnson Syndrome when taking carbamazepine is so severe that FDA mandates genetic testing before prescribing carbamazepine in patients with Asian ancestry."
        
        return DiplotypeResult(
            gene="HLA-B",
            diplotype=diplotype,
            phenotype=phenotype,
            phenotype_display=phenotype_display,
            activity_score=0.0,
            confidence="high" if not missing else "low",
            missing_variants=missing,
            notes=notes
        )


class CYP2C9Caller:
    """
    CYP2C9 diplotype caller. Affects warfarin, NSAIDs, some antidiabetics.
    *1 = normal, *2 (rs1799853) = decreased, *3 (rs1057910) = no function
    """
    def call(self, variants: Dict[str, VariantCall]) -> Optional[DiplotypeResult]:
        expected = ["rs1799853", "rs1057910"]
        missing = [rsid for rsid in expected if rsid not in variants]
        
        if len(missing) == len(expected):
            return None
                
        alleles = []
        if "rs1799853" in variants:
            vc = variants["rs1799853"]
            if vc.is_homozygous_alt: alleles.extend(["*2", "*2"])
            elif vc.is_heterozygous: alleles.append("*2")
        if "rs1057910" in variants:
            vc = variants["rs1057910"]
            if vc.is_homozygous_alt: alleles.extend(["*3", "*3"])
            elif vc.is_heterozygous: alleles.append("*3")
            
        while len(alleles) < 2:
            alleles.append("*1")
            
        if len(alleles) > 2:
            alleles = alleles[:2]
            
        diplotype = f"{alleles[0]}/{alleles[1]}"
        
        score_map = {"*1": 1.0, "*2": 0.5, "*3": 0.0}
        score = sum(score_map[a] for a in alleles)
        
        if score == 2.0:
            phenotype, phenotype_display = "normal_metabolizer", "Normal Metabolizer"
        elif score == 1.5 or (score == 1.0 and "*1" in alleles):
            phenotype, phenotype_display = "intermediate_metabolizer", "Intermediate Metabolizer"
        else:
            phenotype, phenotype_display = "poor_metabolizer", "Poor Metabolizer"
            
        return DiplotypeResult(
            gene="CYP2C9",
            diplotype=diplotype,
            phenotype=phenotype,
            phenotype_display=phenotype_display,
            activity_score=score,
            confidence="high" if not missing else "low",
            missing_variants=missing,
            notes="CYP2C9 diplotype caller. Affects warfarin, NSAIDs, some antidiabetics."
        )


class VKORC1Caller:
    """
    VKORC1 haplotype caller for warfarin sensitivity.
    rs9923231 G>A: AA haplotype = low warfarin dose required, 
    GG = high dose, GA = intermediate
    """
    def call(self, variants: Dict[str, VariantCall]) -> Optional[DiplotypeResult]:
        rsid = "rs9923231"
        missing = [rsid] if rsid not in variants else []
        
        if len(missing) == 1:
            return None
        
        diplotype, phenotype, phenotype_display, score = "G/G", "normal_warfarin_sensitivity", "Normal Warfarin Sensitivity (High Dose)", 2.0
        
        if rsid in variants:
            vc = variants[rsid]
            if vc.is_homozygous_alt:
                diplotype, phenotype, phenotype_display, score = "A/A", "high_warfarin_sensitivity", "High Warfarin Sensitivity (Low Dose)", 0.0
            elif vc.is_heterozygous:
                diplotype, phenotype, phenotype_display, score = "G/A", "moderate_warfarin_sensitivity", "Moderate Warfarin Sensitivity (Intermediate Dose)", 1.0
                
        return DiplotypeResult(
            gene="VKORC1",
            diplotype=diplotype,
            phenotype=phenotype,
            phenotype_display=phenotype_display,
            activity_score=score,
            confidence="high" if not missing else "low",
            missing_variants=missing,
            notes="VKORC1 haplotype caller for warfarin sensitivity. Defines the warfarin dose requirement group."
        )


class TPMTCaller:
    """
    TPMT diplotype caller. Affects thiopurine chemotherapy.
    *1 = normal, *2/*3A/*3B/*3C = loss of function
    """
    def call(self, variants: Dict[str, VariantCall]) -> Optional[DiplotypeResult]:
        expected = ["rs1800462", "rs1142345", "rs1800460"]
        missing = [r for r in expected if r not in variants]
        
        if len(missing) == len(expected):
            return None
        
        mutant_count = 0
        for r in expected:
            if r in variants:
                if variants[r].is_homozygous_alt: mutant_count += 2
                elif variants[r].is_heterozygous: mutant_count += 1
                
        if mutant_count == 0:
            diplotype, phenotype, phenotype_display, score = "*1/*1", "normal_metabolizer", "Normal Metabolizer", 2.0
        elif mutant_count == 1:
            diplotype, phenotype, phenotype_display, score = "*1/Mutant", "intermediate_metabolizer", "Intermediate Metabolizer", 1.0
        else:
            diplotype, phenotype, phenotype_display, score = "Mutant/Mutant", "poor_metabolizer", "Poor Metabolizer", 0.0
            
        return DiplotypeResult(
            gene="TPMT",
            diplotype=diplotype,
            phenotype=phenotype,
            phenotype_display=phenotype_display,
            activity_score=score,
            confidence="high" if not missing else "low",
            missing_variants=missing,
            notes="TPMT diplotype caller. Affects thiopurine chemotherapy."
        )


class SLCO1B1Caller:
    """
    SLCO1B1 *5 allele caller for statin myopathy risk.
    rs4149056 C allele = *5 = decreased transporter function → statin myopathy risk
    """
    def call(self, variants: Dict[str, VariantCall]) -> Optional[DiplotypeResult]:
        rsid = "rs4149056"
        missing = [rsid] if rsid not in variants else []
        
        if len(missing) == 1:
            return None
        
        diplotype, phenotype, phenotype_display, score = "*1/*1", "normal_function", "Normal Function (Normal Risk)", 2.0
        
        if rsid in variants:
            vc = variants[rsid]
            if vc.is_homozygous_alt:
                diplotype, phenotype, phenotype_display, score = "*5/*5", "poor_function", "Poor Function (High Myopathy Risk)", 0.0
            elif vc.is_heterozygous:
                diplotype, phenotype, phenotype_display, score = "*1/*5", "decreased_function", "Decreased Function (Moderate Myopathy Risk)", 1.0
                
        return DiplotypeResult(
            gene="SLCO1B1",
            diplotype=diplotype,
            phenotype=phenotype,
            phenotype_display=phenotype_display,
            activity_score=score,
            confidence="high" if not missing else "low",
            missing_variants=missing,
            notes="SLCO1B1 *5 allele caller for statin myopathy risk. rs4149056 C allele = *5 = decreased transporter function."
        )


class DiplotypePipeline:
    """
    Orchestrates all callers. Takes the full variant dict and returns
    a list of DiplotypeResult for all genes where sufficient data is available.
    """
    def __init__(self):
        self.callers = [
            CYP2C19Caller(), NAT2Caller(), HLABCaller(),
            CYP2C9Caller(), VKORC1Caller(), TPMTCaller(), SLCO1B1Caller()
        ]
    
    def call_all(self, variants: Dict[str, VariantCall]) -> List[DiplotypeResult]:
        results = []
        for caller in self.callers:
            result = caller.call(variants)
            if result is not None:
                results.append(result)
        return results
