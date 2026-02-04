"""Main ATS scoring orchestrator.

Calls all scoring components and produces a weighted composite score.
"""

import json
import logging
import os
from dataclasses import dataclass, field

logger = logging.getLogger("jobflowtrack.scoring.engine")

from scoring.resume_parser import extract_text_from_pdf, ParseResult
from scoring.nlp_analyzer import analyze_text, NLPAnalysis
from scoring.keyword_matcher import match_keywords, KeywordMatchResult
from scoring.format_checker import check_format, FormatCheckResult
from scoring.llm_analyzer import analyze_with_llm, LLMAnalysisResult
from providers.base import LLMProvider


@dataclass
class ScoringResult:
    """Complete ATS scoring result."""
    overall_score: float = 0.0  # 0-100
    keyword_score: float = 0.0
    format_score: float = 0.0
    experience_score: float = 0.0
    education_score: float = 0.0
    skills_matched: list[str] = field(default_factory=list)
    skills_missing: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    llm_analysis: str = ""
    category_breakdown: dict = field(default_factory=dict)
    nlp_analysis: NLPAnalysis | None = None
    keyword_result: KeywordMatchResult | None = None
    format_result: FormatCheckResult | None = None
    llm_result: LLMAnalysisResult | None = None
    success: bool = True
    error: str | None = None


def _load_weights() -> dict:
    """Load scoring weights from config."""
    config_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "config",
        "scoring_weights.json",
    )
    try:
        with open(config_path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        # Defaults matching PLAN.md §6
        return {
            "keyword_match": 0.40,
            "skills_match": 0.20,
            "experience_relevance": 0.15,
            "format_readability": 0.10,
            "action_verbs_metrics": 0.10,
            "education_match": 0.05,
        }


def _compute_action_verb_score(nlp_analysis: NLPAnalysis) -> float:
    """Score based on action verbs and quantified achievements."""
    verb_count = len(nlp_analysis.action_verbs)
    # Target: 8+ unique action verbs = 100
    if verb_count >= 8:
        return 100.0
    elif verb_count >= 4:
        return 60.0 + (verb_count - 4) * 10.0
    elif verb_count >= 1:
        return 20.0 + verb_count * 10.0
    return 0.0


def _compute_skills_score(nlp_analysis: NLPAnalysis, keyword_result: KeywordMatchResult) -> float:
    """Score based on technical skills identification.

    Combines NLP entity extraction with keyword matching.
    Security domain terms get a bonus.
    """
    base_score = keyword_result.score * 0.7  # 70% from keyword match

    # Bonus for security domain terms found
    security_terms = nlp_analysis.security_terms
    sec_term_count = sum(len(v) for v in security_terms.values())
    sec_bonus = min(30.0, sec_term_count * 5.0)  # Up to 30% bonus

    return min(100.0, base_score + sec_bonus)


async def score_resume(
    resume_text: str,
    jd_text: str,
    provider: LLMProvider | None = None,
) -> ScoringResult:
    """Score a resume against a job description.

    Runs the full scoring pipeline:
    1. NLP analysis of both texts
    2. Keyword matching (TF-IDF + fuzzy)
    3. Format compliance check
    4. LLM deep analysis (if provider available)
    5. Weighted composite score

    Args:
        resume_text: Extracted resume text.
        jd_text: Job description text.
        provider: Optional LLM provider for deep analysis.

    Returns:
        ScoringResult with composite score and detailed breakdown.
    """
    if not resume_text or not resume_text.strip():
        return ScoringResult(success=False, error="Resume text is empty")
    if not jd_text or not jd_text.strip():
        return ScoringResult(success=False, error="Job description text is empty")

    logger.info(f"Scoring resume ({len(resume_text)} chars) against JD ({len(jd_text)} chars)")
    weights = _load_weights()

    # 1. NLP Analysis
    resume_nlp = analyze_text(resume_text)
    _jd_nlp = analyze_text(jd_text)  # Used internally

    # 2. Keyword Matching
    keyword_result = match_keywords(jd_text, resume_text)

    # 3. Format Check
    format_result = check_format(resume_text)

    # 4. LLM Analysis (optional)
    llm_result = None
    if provider:
        llm_result = await analyze_with_llm(provider, resume_text, jd_text)

    # 5. Compute component scores
    keyword_score = keyword_result.score
    skills_score = _compute_skills_score(resume_nlp, keyword_result)
    format_score = format_result.score
    action_verb_score = _compute_action_verb_score(resume_nlp)

    # LLM scores (default to moderate if no LLM)
    experience_score = llm_result.experience_score if llm_result and llm_result.success else 50.0
    education_score = llm_result.education_score if llm_result and llm_result.success else 50.0

    # 6. Weighted composite
    overall = (
        keyword_score * weights.get("keyword_match", 0.40)
        + skills_score * weights.get("skills_match", 0.20)
        + experience_score * weights.get("experience_relevance", 0.15)
        + format_score * weights.get("format_readability", 0.10)
        + action_verb_score * weights.get("action_verbs_metrics", 0.10)
        + education_score * weights.get("education_match", 0.05)
    )

    # Collect suggestions from all components
    all_suggestions = list(format_result.suggestions)
    if llm_result and llm_result.success:
        all_suggestions.extend(llm_result.suggestions)
    if keyword_result.missing_keywords:
        top_missing = keyword_result.missing_keywords[:5]
        all_suggestions.append(f"Consider adding these missing keywords: {', '.join(top_missing)}")

    # LLM narrative
    llm_narrative = ""
    if llm_result and llm_result.success:
        llm_narrative = llm_result.overall_narrative

    logger.info(f"Scoring complete: overall={round(overall, 1)}, keyword={round(keyword_score, 1)}, format={round(format_score, 1)}")

    return ScoringResult(
        overall_score=round(overall, 1),
        keyword_score=round(keyword_score, 1),
        format_score=round(format_score, 1),
        experience_score=round(experience_score, 1),
        education_score=round(education_score, 1),
        skills_matched=keyword_result.matched_keywords,
        skills_missing=keyword_result.missing_keywords,
        suggestions=all_suggestions,
        llm_analysis=llm_narrative,
        category_breakdown={
            "keyword_match": round(keyword_score, 1),
            "skills_match": round(skills_score, 1),
            "experience_relevance": round(experience_score, 1),
            "format_readability": round(format_score, 1),
            "action_verbs_metrics": round(action_verb_score, 1),
            "education_match": round(education_score, 1),
        },
        nlp_analysis=resume_nlp,
        keyword_result=keyword_result,
        format_result=format_result,
        llm_result=llm_result,
        success=True,
    )


async def score_resume_from_pdf(
    resume_path: str,
    jd_text: str,
    provider: LLMProvider | None = None,
) -> ScoringResult:
    """Score a resume PDF against a job description.

    Convenience wrapper that parses the PDF first, then scores.

    Args:
        resume_path: Path to the resume PDF file.
        jd_text: Job description text.
        provider: Optional LLM provider.

    Returns:
        ScoringResult.
    """
    parse_result = extract_text_from_pdf(resume_path)
    if not parse_result.success or not parse_result.text:
        return ScoringResult(
            success=False,
            error=f"Failed to extract resume text: {parse_result.error}",
        )

    return await score_resume(parse_result.text, jd_text, provider)
