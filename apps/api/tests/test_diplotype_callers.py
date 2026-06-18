import pytest
from services.diplotype_caller import (
    CYP2C19Caller, NAT2Caller, HLABCaller, 
    CYP2C9Caller, VKORC1Caller, TPMTCaller, SLCO1B1Caller
)
from services.file_parsers import VariantCall

def make_variant(rsid, chrom, pos, ref, alt, genotype_tuple) -> VariantCall:
    """Helper to create a VariantCall for testing."""
    allele1, allele2 = genotype_tuple
    return VariantCall(
        rsid=rsid, chromosome=chrom, position=pos,
        reference_allele=ref, alternate_allele=alt,
        genotype=genotype_tuple,
        is_homozygous_alt=(allele1 == alt and allele2 == alt),
        is_heterozygous=(allele1 != allele2),
        is_homozygous_ref=(allele1 == ref and allele2 == ref),
        raw_genotype_string=f"{allele1}/{allele2}"
    )

class TestCYP2C19Caller:
    """Tests derived from CPIC CYP2C19 allele definition table v5.1"""
    
    def setup_method(self):
        self.caller = CYP2C19Caller()
    
    def test_star2_homozygous_is_poor_metabolizer(self):
        """CYP2C19 *2/*2 = Poor Metabolizer (no function/no function)"""
        variants = {
            "rs4244285": make_variant("rs4244285", "10", 94781859, "G", "A", ("A", "A")),  # *2 homozygous
            "rs4986893": make_variant("rs4986893", "10", 94762706, "G", "A", ("G", "G")),  # *3 not present
            "rs12248560": make_variant("rs12248560", "10", 94781858, "C", "T", ("C", "C")),  # *17 not present
        }
        result = self.caller.call(variants)
        assert result is not None
        assert result.phenotype == "poor_metabolizer"
        assert result.activity_score == 0.0
        assert "*2/*2" in result.diplotype
    
    def test_star1_star2_is_intermediate_metabolizer(self):
        """CYP2C19 *1/*2 = Intermediate Metabolizer"""
        variants = {
            "rs4244285": make_variant("rs4244285", "10", 94781859, "G", "A", ("G", "A")),  # *2 heterozygous
            "rs4986893": make_variant("rs4986893", "10", 94762706, "G", "A", ("G", "G")),
            "rs12248560": make_variant("rs12248560", "10", 94781858, "C", "T", ("C", "C")),
        }
        result = self.caller.call(variants)
        assert result.phenotype == "intermediate_metabolizer"
        assert result.activity_score == 1.0
    
    def test_star17_homozygous_is_ultra_rapid(self):
        """CYP2C19 *17/*17 = Ultra-Rapid Metabolizer"""
        variants = {
            "rs4244285": make_variant("rs4244285", "10", 94781859, "G", "A", ("G", "G")),
            "rs4986893": make_variant("rs4986893", "10", 94762706, "G", "A", ("G", "G")),
            "rs12248560": make_variant("rs12248560", "10", 94781858, "C", "T", ("T", "T")),  # *17 homozygous
        }
        result = self.caller.call(variants)
        assert result.phenotype == "ultra_rapid_metabolizer"
        assert result.activity_score >= 2.0
    
    def test_all_reference_is_normal_metabolizer(self):
        """CYP2C19 *1/*1 = Normal Metabolizer"""
        variants = {
            "rs4244285": make_variant("rs4244285", "10", 94781859, "G", "A", ("G", "G")),
            "rs4986893": make_variant("rs4986893", "10", 94762706, "G", "A", ("G", "G")),
            "rs12248560": make_variant("rs12248560", "10", 94781858, "C", "T", ("C", "C")),
        }
        result = self.caller.call(variants)
        assert result.phenotype == "normal_metabolizer"
        assert result.activity_score == 2.0
    
    def test_missing_all_variants_returns_none(self):
        """If no CYP2C19 variants are in the uploaded file, return None (not called)."""
        result = self.caller.call({})
        assert result is None
    
    def test_star3_homozygous_is_poor_metabolizer(self):
        """CYP2C19 *3/*3 = Poor Metabolizer (*3 = rs4986893 A allele)"""
        variants = {
            "rs4244285": make_variant("rs4244285", "10", 94781859, "G", "A", ("G", "G")),
            "rs4986893": make_variant("rs4986893", "10", 94762706, "G", "A", ("A", "A")),  # *3 hom
            "rs12248560": make_variant("rs12248560", "10", 94781858, "C", "T", ("C", "C")),
        }
        result = self.caller.call(variants)
        assert result.phenotype == "poor_metabolizer"
        assert result.activity_score == 0.0

class TestNAT2Caller:
    """Tests for NAT2 acetylator status"""
    
    def setup_method(self):
        self.caller = NAT2Caller()
    
    def test_all_reference_is_rapid_acetylator(self):
        """NAT2 *4/*4 (all reference) = Rapid Acetylator"""
        # All NAT2 positions at reference allele
        variants = {
            "rs1801279": make_variant("rs1801279", "8", 18257854, "G", "A", ("G", "G")),
            "rs1041983": make_variant("rs1041983", "8", 18258103, "C", "T", ("C", "C")),
            "rs1801280": make_variant("rs1801280", "8", 18258448, "T", "C", ("T", "T")),
            "rs1799929": make_variant("rs1799929", "8", 18259158, "C", "T", ("C", "C")),
            "rs1799930": make_variant("rs1799930", "8", 18259681, "G", "A", ("G", "G")),
            "rs1208": make_variant("rs1208", "8", 18260640, "A", "G", ("A", "A")),
            "rs1799931": make_variant("rs1799931", "8", 18261022, "G", "A", ("G", "G")),
        }
        result = self.caller.call(variants)
        assert result is not None
        assert result.phenotype == "rapid_acetylator"
    
    def test_slow_acetylator_with_two_slow_haplotypes(self):
        """Homozygous slow haplotype = slow acetylator"""
        variants = {
            "rs1801279": make_variant("rs1801279", "8", 18257854, "G", "A", ("G", "G")),
            "rs1041983": make_variant("rs1041983", "8", 18258103, "C", "T", ("C", "C")),
            "rs1801280": make_variant("rs1801280", "8", 18258448, "T", "C", ("T", "T")),
            "rs1799929": make_variant("rs1799929", "8", 18259158, "C", "T", ("C", "C")),
            "rs1799930": make_variant("rs1799930", "8", 18259681, "G", "A", ("A", "A")),  # slow
            "rs1208": make_variant("rs1208", "8", 18260640, "A", "G", ("G", "G")),         # slow
            "rs1799931": make_variant("rs1799931", "8", 18261022, "G", "A", ("G", "G")),
        }
        result = self.caller.call(variants)
        assert result.phenotype == "slow_acetylator"

class TestHLABCaller:
    
    def setup_method(self):
        self.caller = HLABCaller()
    
    def test_proxy_snp_present_flags_carrier(self):
        """rs2844682 C allele = proxy for HLA-B*15:02"""
        variants = {
            "rs2844682": make_variant("rs2844682", "6", 31269823, "T", "C", ("T", "C")),  # heterozygous carrier
        }
        result = self.caller.call(variants)
        assert result is not None
        assert result.phenotype == "hla_b_1502_carrier"
    
    def test_reference_is_non_carrier(self):
        variants = {
            "rs2844682": make_variant("rs2844682", "6", 31269823, "T", "C", ("T", "T")),  # reference
        }
        result = self.caller.call(variants)
        assert result.phenotype == "hla_b_1502_non_carrier"

class TestCYP2C9Caller:
    
    def setup_method(self):
        self.caller = CYP2C9Caller()
        
    def test_all_reference_is_normal_metabolizer(self):
        """CYP2C9 *1/*1 = Normal Metabolizer"""
        variants = {
            "rs1799853": make_variant("rs1799853", "10", 94762706, "C", "T", ("C", "C")),
            "rs1057910": make_variant("rs1057910", "10", 94762706, "A", "C", ("A", "A")),
        }
        result = self.caller.call(variants)
        assert result is not None
        assert result.phenotype == "normal_metabolizer"
        
    def test_star2_homozygous_is_poor_metabolizer(self):
        """CYP2C9 *2/*2 = Poor Metabolizer"""
        variants = {
            "rs1799853": make_variant("rs1799853", "10", 94762706, "C", "T", ("T", "T")),
            "rs1057910": make_variant("rs1057910", "10", 94762706, "A", "C", ("A", "A")),
        }
        result = self.caller.call(variants)
        assert result.phenotype == "poor_metabolizer"
        
    def test_star1_star3_is_intermediate_metabolizer(self):
        """CYP2C9 *1/*3 = Intermediate Metabolizer"""
        variants = {
            "rs1799853": make_variant("rs1799853", "10", 94762706, "C", "T", ("C", "C")),
            "rs1057910": make_variant("rs1057910", "10", 94762706, "A", "C", ("A", "C")),
        }
        result = self.caller.call(variants)
        assert result.phenotype == "intermediate_metabolizer"

class TestVKORC1Caller:
    
    def setup_method(self):
        self.caller = VKORC1Caller()
        
    def test_reference_is_normal(self):
        """VKORC1 rs9923231 G/G = Normal Warfarin Sensitivity"""
        variants = {
            "rs9923231": make_variant("rs9923231", "16", 31102237, "G", "A", ("G", "G")),
        }
        result = self.caller.call(variants)
        assert result is not None
        assert result.phenotype == "normal_warfarin_sensitivity"
        
    def test_homozygous_alt_is_high_sensitivity(self):
        """VKORC1 rs9923231 A/A = High Warfarin Sensitivity"""
        variants = {
            "rs9923231": make_variant("rs9923231", "16", 31102237, "G", "A", ("A", "A")),
        }
        result = self.caller.call(variants)
        assert result.phenotype == "high_warfarin_sensitivity"

class TestTPMTCaller:
    
    def setup_method(self):
        self.caller = TPMTCaller()
        
    def test_reference_is_normal_metabolizer(self):
        variants = {
            "rs1800462": make_variant("rs1800462", "6", 18139214, "G", "C", ("G", "G")),
            "rs1142345": make_variant("rs1142345", "6", 18130687, "T", "G", ("T", "T")),
            "rs1800460": make_variant("rs1800460", "6", 18130918, "G", "A", ("G", "G")),
        }
        result = self.caller.call(variants)
        assert result is not None
        assert result.phenotype == "normal_metabolizer"
        
    def test_one_mutant_is_intermediate_metabolizer(self):
        variants = {
            "rs1800462": make_variant("rs1800462", "6", 18139214, "G", "C", ("G", "C")),
            "rs1142345": make_variant("rs1142345", "6", 18130687, "T", "G", ("T", "T")),
            "rs1800460": make_variant("rs1800460", "6", 18130918, "G", "A", ("G", "G")),
        }
        result = self.caller.call(variants)
        assert result.phenotype == "intermediate_metabolizer"

class TestSLCO1B1Caller:
    
    def setup_method(self):
        self.caller = SLCO1B1Caller()
        
    def test_reference_is_normal_function(self):
        variants = {
            "rs4149056": make_variant("rs4149056", "12", 21178612, "T", "C", ("T", "T")),
        }
        result = self.caller.call(variants)
        assert result is not None
        assert result.phenotype == "normal_function"
        
    def test_heterozygous_is_decreased_function(self):
        variants = {
            "rs4149056": make_variant("rs4149056", "12", 21178612, "T", "C", ("T", "C")),
        }
        result = self.caller.call(variants)
        assert result.phenotype == "decreased_function"
        
    def test_homozygous_alt_is_poor_function(self):
        variants = {
            "rs4149056": make_variant("rs4149056", "12", 21178612, "T", "C", ("C", "C")),
        }
        result = self.caller.call(variants)
        assert result.phenotype == "poor_function"
