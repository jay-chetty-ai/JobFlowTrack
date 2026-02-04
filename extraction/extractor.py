"""LLM prompt building + JSON response parsing for job data extraction."""

import json
import logging
from dataclasses import dataclass, field
from typing import Optional

from providers.base import LLMProvider

logger = logging.getLogger("jobflowtrack.extraction.extractor")


@dataclass
class ExtractedJobData:
    """Structured job data extracted from a URL."""
    company: Optional[str] = None
    position: Optional[str] = None
    job_url: Optional[str] = None
    source: Optional[str] = None
    source_detail: Optional[str] = None
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    location: Optional[str] = None
    work_type: Optional[str] = None
    jd_text: Optional[str] = None


@dataclass
class ExtractionResult:
    """Result from job data extraction."""
    data: ExtractedJobData
    warnings: list[str] = field(default_factory=list)
    success: bool = True
    error: Optional[str] = None
    raw_response: str = ""


EXTRACTION_PROMPT = """You are a structured data extraction tool. Extract job posting information 
from the text below. Return ONLY valid JSON — no markdown, no commentary.

Rules:
- Extract the EXACT job description text. Do NOT rephrase, summarize, or
  alter the wording in any way. Copy it verbatim from the posting.
- Include only job-specific description content. Exclude generic company 
  boilerplate (equal opportunity statements, general company descriptions
  not specific to this role, legal disclaimers, benefits that are 
  company-wide policies).
- For salary: extract numbers only if explicitly stated. Do not guess.
- For work_type: must be exactly one of "remote", "hybrid", or "onsite",
  or null if unclear.
- For source_detail: include the hiring team or recruiter name if visible.

Return this exact JSON structure:
{{
  "company": "<string or null>",
  "position": "<string or null>", 
  "salary_min": <integer or null>,
  "salary_max": <integer or null>,
  "location": "<string or null>",
  "work_type": "<remote|hybrid|onsite or null>",
  "jd_text": "<verbatim job description text>",
  "source_detail": "<string or null>"
}}

--- PAGE CONTENT ---
{page_text}"""


async def extract_job_data(
    provider: LLMProvider,
    page_text: str,
    url: str,
    detected_source: str
) -> ExtractionResult:
    """Extract structured job data from page text using LLM.
    
    Args:
        provider: An LLMProvider instance (from factory).
        page_text: Cleaned text content from job page.
        url: Original URL for context.
        detected_source: Auto-detected source from URL domain.
        
    Returns:
        ExtractionResult with structured job data and warnings.
    """
    if not page_text or not page_text.strip():
        return ExtractionResult(
            data=ExtractedJobData(job_url=url, source=detected_source),
            success=False,
            error="No page text provided for extraction"
        )
    
    prompt = EXTRACTION_PROMPT.format(page_text=page_text)
    
    try:
        logger.info(f"Starting job data extraction (text: {len(page_text)} chars)")
        
        raw_response = await provider.analyze(prompt, context={
            "task": "job_extraction",
            "url": url,
            "text_length": len(page_text)
        })
        
        logger.info(f"LLM extraction complete (response: {len(raw_response)} chars)")
        
        return _parse_extraction_response(raw_response, url, detected_source)
        
    except Exception as e:
        logger.error(f"Job extraction failed: {e}")
        return ExtractionResult(
            data=ExtractedJobData(job_url=url, source=detected_source),
            success=False,
            error=f"LLM extraction failed: {str(e)}",
            raw_response=""
        )


def _parse_extraction_response(
    response: str,
    url: str,
    detected_source: str
) -> ExtractionResult:
    """Parse LLM response into structured extraction result.
    
    Uses the same JSON parsing strategy as scoring/llm_analyzer.py with
    code fence stripping and fallback handling.
    
    Args:
        response: Raw LLM response text.
        url: Original URL for context.
        detected_source: Auto-detected source from URL domain.
        
    Returns:
        ExtractionResult with parsed job data.
    """
    if not response:
        return ExtractionResult(
            data=ExtractedJobData(job_url=url, source=detected_source),
            success=False,
            error="Empty LLM response",
            raw_response=""
        )
    
    # Try to extract JSON from the response
    json_str = response.strip()
    
    # Remove markdown code fences if present (same pattern as llm_analyzer.py)
    if "```" in json_str:
        import re
        match = re.search(r'```(?:json)?\s*(.*?)\s*```', json_str, re.DOTALL)
        if match:
            json_str = match.group(1)
    
    # Find JSON object boundaries
    start = json_str.find("{")
    end = json_str.rfind("}") + 1
    if start >= 0 and end > start:
        json_str = json_str[start:end]
    
    try:
        data = json.loads(json_str)
        
        # Extract and validate data
        extracted = ExtractedJobData(
            company=_safe_string(data.get("company")),
            position=_safe_string(data.get("position")),
            job_url=url,  # Always use the original URL
            source=detected_source,  # Always use detected source
            source_detail=_safe_string(data.get("source_detail")),
            salary_min=_safe_integer(data.get("salary_min")),
            salary_max=_safe_integer(data.get("salary_max")),
            location=_safe_string(data.get("location")),
            work_type=_normalize_work_type(data.get("work_type")),
            jd_text=_safe_string(data.get("jd_text"))
        )
        
        # Generate warnings for missing fields
        warnings = []
        if not extracted.company:
            warnings.append("Company name not found in posting")
        if not extracted.position:
            warnings.append("Position title not found in posting")
        if not extracted.salary_min and not extracted.salary_max:
            warnings.append("Salary range not found in posting")
        if not extracted.location:
            warnings.append("Location not found in posting")
        if not extracted.work_type:
            warnings.append("Work type (remote/hybrid/onsite) not found in posting")
        if not extracted.jd_text:
            warnings.append("Job description text not found in posting")
        
        return ExtractionResult(
            data=extracted,
            warnings=warnings,
            success=True,
            raw_response=response
        )
        
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        logger.warning(f"Could not parse structured JSON from LLM response: {e}")
        
        # Fallback: return basic data with URL and source
        return ExtractionResult(
            data=ExtractedJobData(job_url=url, source=detected_source),
            success=False,
            error="Could not parse structured JSON from LLM response",
            raw_response=response
        )


def _safe_string(value) -> Optional[str]:
    """Safely extract string value, returning None for null/empty."""
    if value is None or value == "null":
        return None
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned if cleaned else None
    return str(value).strip() if str(value).strip() else None


def _safe_integer(value) -> Optional[int]:
    """Safely extract integer value, returning None for null/invalid."""
    if value is None or value == "null":
        return None
    
    try:
        # Handle string representations
        if isinstance(value, str):
            # Clean up common salary formats
            cleaned = value.replace("$", "").replace(",", "").replace("k", "000").replace("K", "000")
            return int(float(cleaned))
        
        # Handle numeric types
        return int(value)
    except (ValueError, TypeError):
        return None


def _normalize_work_type(value) -> Optional[str]:
    """Normalize work type to valid enum values."""
    if value is None or value == "null":
        return None
    
    if isinstance(value, str):
        value = value.lower().strip()
        
        # Map variations to standard values
        if value in ["remote", "fully remote", "100% remote"]:
            return "remote"
        elif value in ["hybrid", "hybrid remote", "flexible", "partly remote"]:
            return "hybrid"
        elif value in ["onsite", "on-site", "office", "in-person", "on site"]:
            return "onsite"
    
    return None