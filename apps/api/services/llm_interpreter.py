import json
import asyncio
from dataclasses import dataclass
from typing import List, Dict, Any
from google import genai
from google.genai import types as genai_types

from services.south_asian_calibrator import EnrichedDiplotypeResult
from services.ancestry_estimator import AncestryResult

@dataclass
class GeneInterpretation:
    gene: str
    what_this_gene_does: str
    your_result_explained: str
    south_asian_context: str
    affected_medications: List[Dict[str, str]]
    what_to_tell_your_doctor: str
    reassurance_note: str

def serialize_guideline(g: Any) -> Dict[str, Any]:
    """Safely convert a SQLAlchemy model, Pydantic model, or dict to dict."""
    if hasattr(g, 'dict'):
        return g.dict()
    elif hasattr(g, '__table__'):
        return {c.name: str(getattr(g, c.name)) for c in g.__table__.columns}
    elif isinstance(g, dict):
        return g
    return {"data": str(g)}

class LLMInterpreter:
    
    def __init__(self, api_key: str):
        # google-genai SDK (v1.x) — replaces deprecated google-generativeai
        self._client = genai.Client(api_key=api_key)
        self._model = "gemini-2.5-flash"
        
        self.system_prompt = """
        You are a clinical genetics educator working for Prakriti, a pharmacogenomics platform 
        specifically designed for South Asian populations. Your job is to translate structured 
        genomic data into clear, compassionate, accurate explanations for patients and their families.
        
        CRITICAL RULES:
        1. You are an EDUCATOR, not a diagnostician. Never say "you have" a condition.
        2. Always end explanations with "Discuss this with your doctor or pharmacist before making any medication changes."
        3. Be specific about South Asian context when it's clinically relevant.
        4. Use plain English. No jargon without immediate plain-language definition.
        5. Be reassuring but accurate about uncertainty.
        6. Never invent data. Only explain what you are given.
        7. Tone: warm, precise, South Asian cultural context awareness.
        """
    
    async def interpret_gene_result(
        self, 
        enriched_result: EnrichedDiplotypeResult,
        guidelines: List[Any],
        ancestry_result: AncestryResult
    ) -> GeneInterpretation:
        """
        Generates a complete plain-language interpretation for one gene's results.
        """
        
        guidelines_json = json.dumps([serialize_guideline(g) for g in guidelines], indent=2)
        
        prompt = f"""
        Generate a plain-language explanation for this pharmacogenomics result.
        
        PATIENT DATA:
        - Gene: {enriched_result.gene}
        - Diplotype: {enriched_result.diplotype}
        - Phenotype: {enriched_result.phenotype_display}
        - Activity Score: {enriched_result.activity_score}
        
        SOUTH ASIAN CONTEXT:
        - Ancestry Confidence: {ancestry_result.sas_confidence:.0%} South Asian
        - Frequency in South Asian population: {enriched_result.sas_allele_frequency:.1%}
        - Frequency in global population: {enriched_result.global_allele_frequency:.1%}
        - South Asian note: {enriched_result.sas_context_note}
        
        CPIC GUIDELINES (these are the facts — explain them, do not add to them):
        {guidelines_json}
        
        Generate a JSON response with exactly these fields:
        {{
            "what_this_gene_does": "2-3 sentences explaining the gene's biological role",
            "your_result_explained": "2-3 sentences explaining what their specific diplotype means",
            "south_asian_context": "1-2 sentences on why SAS calibration matters for this gene specifically, only if relevant",
            "affected_medications": [
                {{
                    "drug_name": "...",
                    "impact": "...",
                    "recommendation": "...",
                    "severity": "high|moderate|low"
                }}
            ],
            "what_to_tell_your_doctor": "1-2 sentences of specific talking points",
            "reassurance_note": "1 sentence that is accurate and compassionate"
        }}
        
        Return ONLY valid JSON. No markdown, no preamble.
        """
        
        _cfg = genai_types.GenerateContentConfig(
            system_instruction=self.system_prompt,
        )
        for attempt in range(5):
            try:
                response = await self._client.aio.models.generate_content(
                    model=self._model,
                    contents=prompt,
                    config=_cfg,
                )
                return self._parse_json_response(response.text, enriched_result)
            except Exception as e:
                if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                    print(f"  [LLM] 429 Rate Limit hit for {enriched_result.gene}, retrying in {4 * (attempt+1)}s...")
                    await asyncio.sleep(4 * (attempt + 1))
                    continue
                elif isinstance(e, json.JSONDecodeError):
                    # Fallback retry with explicit instruction
                    retry_prompt = prompt + "\n\nFAILED. You must return ONLY raw JSON format without markdown ticks. Fix the formatting."
                    try:
                        response = await self._client.aio.models.generate_content(
                            model=self._model,
                            contents=retry_prompt,
                            config=_cfg,
                        )
                        return self._parse_json_response(response.text, enriched_result)
                    except Exception as inner_e:
                        print(f"  [LLM] Retry Exception for {enriched_result.gene}: {type(inner_e).__name__}: {inner_e}")
                        return self._fallback_interpretation(enriched_result, guidelines)
                else:
                    print(f"  [LLM] Exception for {enriched_result.gene}: {type(e).__name__}: {e}")
                    return self._fallback_interpretation(enriched_result, guidelines)
        
        print(f"  [LLM] Exhausted retries for {enriched_result.gene}.")
        return self._fallback_interpretation(enriched_result, guidelines)

    def _parse_json_response(self, text: str, enriched_result: EnrichedDiplotypeResult) -> GeneInterpretation:
        text = text.strip()
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            text = text.split("```")[1].split("```")[0]
            
        data = json.loads(text.strip())
        return GeneInterpretation(
            gene=enriched_result.gene,
            what_this_gene_does=data.get("what_this_gene_does", ""),
            your_result_explained=data.get("your_result_explained", ""),
            south_asian_context=data.get("south_asian_context", ""),
            affected_medications=data.get("affected_medications", []),
            what_to_tell_your_doctor=data.get("what_to_tell_your_doctor", ""),
            reassurance_note=data.get("reassurance_note", "")
        )

    def _fallback_interpretation(
        self, 
        result: EnrichedDiplotypeResult, 
        guidelines: List[Any]
    ) -> GeneInterpretation:
        """Provides a safe, factual interpretation if the LLM API fails."""
        meds = []
        for g in guidelines:
            d = serialize_guideline(g)
            # GuidelineRecommendation uses drug_name / recommendation_text;
            # dict representations may vary — try all known keys in order.
            drug = (
                d.get('drug_name')
                or d.get('drug')
                or 'Unknown medication'
            )
            rec = (
                d.get('recommendation_text')
                or d.get('recommendation_summary')
                or 'Follow standard clinical guidelines.'
            )
            severity = d.get('severity', 'moderate')
            meds.append({
                "drug_name": drug,
                "impact": "Actionable phenotype detected.",
                "recommendation": rec,
                "severity": severity,
            })
            
        return GeneInterpretation(
            gene=result.gene,
            what_this_gene_does=f"The {result.gene} gene is involved in processing certain medications.",
            your_result_explained=f"Your genotype is {result.diplotype}, associated with a {result.phenotype_display} phenotype.",
            south_asian_context=result.sas_context_note,
            affected_medications=meds,
            what_to_tell_your_doctor=f"I have a {result.phenotype_display} phenotype for {result.gene}.",
            reassurance_note="Discuss this with your doctor or pharmacist before making any medication changes."
        )
    
    async def generate_report_summary(
        self,
        all_results: List[EnrichedDiplotypeResult],
        ancestry_result: AncestryResult,
        high_concern_count: int
    ) -> str:
        """
        Generates the overall report summary paragraph shown at the top of the report.
        """
        prompt = f"""
        Generate a 3-4 sentence plain-language summary for a pharmacogenomics report.
        
        Total genes tested: {len(all_results)}
        High concern findings: {high_concern_count}
        Ancestry Context: {ancestry_result.sas_confidence:.0%} South Asian confidence.
        
        Rules:
        - Factual, warm, not alarming.
        - Highlight if there are actionable medications they should discuss with their doctor.
        - Mention the South Asian calibration if confidence is High or Moderate.
        - End with: "This report is for educational purposes. Always consult your doctor before changing medications."
        - Return ONLY the summary text. No markdown. No intro.
        """
        
        for attempt in range(5):
            try:
                response = await self._client.aio.models.generate_content(
                    model=self._model,
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        system_instruction=self.system_prompt,
                    ),
                )
                return response.text.strip()
            except Exception as e:
                if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                    await asyncio.sleep(4 * (attempt + 1))
                    continue
                else:
                    break
                    
        return (
            f"We analyzed {len(all_results)} key pharmacogenomics genes "
            f"and found {high_concern_count} high-concern interactions. "
            "These results have been calibrated for South Asian allele frequencies where applicable. "
            "This report is for educational purposes. Always consult your doctor before changing medications."
        )
