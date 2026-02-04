"""LLM-based deep analysis for resume scoring.

Uses the providers/ abstraction layer to send resume + JD for semantic analysis.
"""

import json
import logging
from dataclasses import dataclass, field

from providers.base import LLMProvider

logger = logging.getLogger("jobflowtrack.scoring.llm")


@dataclass
class LLMAnalysisResult:
    """Result from LLM deep analysis."""
    experience_score: float = 0.0  # 0-100
    education_score: float = 0.0  # 0-100
    suggestions: list[str] = field(default_factory=list)
    strengths: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    overall_narrative: str = ""
    raw_response: str = ""
    success: bool = True
    error: str | None = None


ANALYSIS_PROMPT = """Analyze this resume against the job description. Return ONLY valid JSON with this exact structure (no markdown, no code fences):

{{
  "experience_score": <0-100 integer>,
  "education_score": <0-100 integer>,
  "strengths": ["strength1", "strength2", ...],
  "gaps": ["gap1", "gap2", ...],
  "suggestions": ["suggestion1", "suggestion2", ...],
  "overall_narrative": "A 2-3 sentence summary of resume fit."
}}

Scoring criteria:
- experience_score: How well does the resume's work experience match the JD's requirements? Consider relevance, seniority level, domain expertise.
- education_score: How well does the resume's education match the JD's requirements? Consider degree level, field of study, certifications.
- strengths: What does the candidate bring that aligns well with the role?
- gaps: What's missing or weak relative to the JD requirements?
- suggestions: Specific, actionable improvements to the resume for this role.

JOB DESCRIPTION:
{jd_text}

RESUME:
{resume_text}"""


async def analyze_with_llm(
    provider: LLMProvider,
    resume_text: str,
    jd_text: str,
) -> LLMAnalysisResult:
    """Perform deep semantic analysis of resume vs JD using LLM.

    Args:
        provider: An LLMProvider instance (from factory).
        resume_text: Extracted resume text.
        jd_text: Job description text.

    Returns:
        LLMAnalysisResult with scores, suggestions, and narrative.
    """
    if not resume_text or not jd_text:
        return LLMAnalysisResult(
            success=False,
            error="Both resume text and JD text are required",
        )

    prompt = ANALYSIS_PROMPT.format(
        jd_text=jd_text[:5000],  # Cap to avoid token limits
        resume_text=resume_text[:5000],
    )

    try:
        logger.info(f"Starting LLM analysis (resume: {len(resume_text)} chars, JD: {len(jd_text)} chars)")
        raw_response = await provider.analyze(prompt, context={
            "task": "resume_analysis",
            "resume_length": len(resume_text),
            "jd_length": len(jd_text),
        })
        logger.info(f"LLM analysis complete (response: {len(raw_response)} chars)")

        return _parse_llm_response(raw_response)

    except Exception as e:
        logger.error(f"LLM analysis failed: {e}")
        return LLMAnalysisResult(
            success=False,
            error=f"LLM analysis failed: {str(e)}",
            raw_response="",
        )


def _parse_llm_response(response: str) -> LLMAnalysisResult:
    """Parse LLM response into structured result.

    Attempts to extract JSON from the response. Falls back to
    a basic parse if strict JSON fails.

    Args:
        response: Raw LLM response text.

    Returns:
        LLMAnalysisResult parsed from the response.
    """
    if not response:
        return LLMAnalysisResult(success=False, error="Empty LLM response", raw_response="")

    # Try to extract JSON from the response
    json_str = response.strip()

    # Remove markdown code fences if present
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

        return LLMAnalysisResult(
            experience_score=_clamp_score(data.get("experience_score", 50)),
            education_score=_clamp_score(data.get("education_score", 50)),
            suggestions=data.get("suggestions", []),
            strengths=data.get("strengths", []),
            gaps=data.get("gaps", []),
            overall_narrative=data.get("overall_narrative", ""),
            raw_response=response,
            success=True,
        )
    except (json.JSONDecodeError, KeyError, TypeError):
        # Fallback: use the raw response as narrative
        return LLMAnalysisResult(
            experience_score=50,
            education_score=50,
            suggestions=["Review the raw LLM analysis for detailed insights"],
            overall_narrative=response[:500],
            raw_response=response,
            success=True,
            error="Could not parse structured JSON from LLM response",
        )


def _clamp_score(value) -> float:
    """Clamp a score value to 0-100 range."""
    try:
        v = float(value)
        return max(0.0, min(100.0, v))
    except (TypeError, ValueError):
        return 50.0
