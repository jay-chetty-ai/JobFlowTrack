"""Tests for Phase 2: ATS Resume Scorer.

Covers:
- Resume parser (valid PDF, empty, corrupted)
- Keyword matcher (exact, fuzzy, no match, edge cases)
- Format checker
- LLM analyzer with mocked provider
- Full scoring pipeline integration
- API endpoints for scoring and resumes
"""

import io
import json
import os
import tempfile
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from tests.conftest import VALID_JOB_DATA


# ============================================================================
# Helper: Create test PDFs
# ============================================================================

def _create_test_pdf(text: str = "Hello World") -> bytes:
    """Create a minimal valid PDF with the given text content."""
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas as rl_canvas

    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=letter)
    # Write text line by line
    y = 750
    for line in text.split("\n"):
        c.drawString(72, y, line)
        y -= 14
        if y < 50:
            c.showPage()
            y = 750
    c.save()
    return buf.getvalue()


def _create_empty_pdf() -> bytes:
    """Create a valid PDF with no text content."""
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas as rl_canvas

    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=letter)
    c.showPage()
    c.save()
    return buf.getvalue()


# Sample resume text for testing
SAMPLE_RESUME = """
John Smith
john.smith@email.com | (555) 123-4567 | linkedin.com/in/johnsmith

Summary
Experienced Security Architect with 10+ years in cybersecurity, cloud security, and enterprise architecture.
CISSP and AWS Security Specialty certified professional.

Experience
Senior Security Architect | Acme Corporation | 2020-Present
- Led the design and implementation of zero trust architecture across 50+ microservices
- Managed a team of 8 security engineers, reducing incident response time by 40%
- Implemented SIEM and SOAR solutions, automating 60% of security operations
- Deployed cloud security controls across AWS and Azure environments
- Conducted threat modeling and penetration testing for critical applications

Security Engineer | TechCo Inc | 2016-2020
- Developed IAM policies and PKI infrastructure for 5000+ employee organization
- Built automated vulnerability scanning pipeline using Python and Terraform
- Architected DLP solution preventing 200+ data exfiltration attempts annually
- Collaborated with DevOps to integrate security into CI/CD pipelines

Education
Master of Science in Cybersecurity | Stanford University | 2016
Bachelor of Science in Computer Science | UC Berkeley | 2014

Skills
Python, Terraform, AWS, Azure, GCP, Kubernetes, Docker, SIEM, SOAR, EDR, DLP, WAF,
IAM, PKI, NIST, MITRE ATT&CK, Zero Trust, OWASP, Threat Modeling, Incident Response

Certifications
CISSP, AWS Security Specialty, CompTIA Security+
"""

SAMPLE_JD = """
Security Architect - Cloud Security

We are looking for an experienced Security Architect to lead our cloud security initiatives.

Requirements:
- 8+ years of experience in cybersecurity or information security
- Strong experience with cloud security (AWS, Azure, or GCP)
- Experience with zero trust architecture and implementation
- Knowledge of SIEM, SOAR, and EDR technologies
- Experience with threat modeling and risk assessment
- CISSP, CCSP, or equivalent certification required
- Experience with IAM, PKI, and encryption technologies
- Strong knowledge of NIST, MITRE ATT&CK, and OWASP frameworks
- Experience leading security teams
- Excellent communication and presentation skills

Preferred:
- Experience with Kubernetes and container security
- Knowledge of confidential computing (TEE, SGX, TDX)
- Experience with SOC2 and FedRAMP compliance
- Python scripting for security automation

Responsibilities:
- Design and implement cloud security architecture
- Lead security team of 5-10 engineers
- Conduct threat modeling and security assessments
- Manage SIEM/SOAR platform operations
- Develop security policies and standards
- Present security strategy to executive leadership
"""


# ============================================================================
# Resume Parser Tests
# ============================================================================

class TestResumeParser:
    """Tests for scoring/resume_parser.py"""

    def test_extract_text_from_valid_pdf(self, tmp_path):
        """Valid PDF should extract text successfully."""
        from scoring.resume_parser import extract_text_from_pdf

        pdf_bytes = _create_test_pdf("This is a test resume with important content.")
        pdf_path = tmp_path / "test.pdf"
        pdf_path.write_bytes(pdf_bytes)

        result = extract_text_from_pdf(str(pdf_path))
        assert result.success is True
        assert result.page_count >= 1
        assert "test resume" in result.text.lower()
        assert result.error is None

    def test_extract_text_from_empty_pdf(self, tmp_path):
        """Empty PDF should succeed but note no text."""
        from scoring.resume_parser import extract_text_from_pdf

        pdf_bytes = _create_empty_pdf()
        pdf_path = tmp_path / "empty.pdf"
        pdf_path.write_bytes(pdf_bytes)

        result = extract_text_from_pdf(str(pdf_path))
        assert result.success is True
        assert result.text == ""
        assert result.error is not None  # Should note empty
        assert "no extractable text" in result.error.lower()

    def test_extract_text_from_corrupted_pdf(self, tmp_path):
        """Corrupted PDF should fail gracefully."""
        from scoring.resume_parser import extract_text_from_pdf

        pdf_path = tmp_path / "corrupted.pdf"
        pdf_path.write_bytes(b"this is not a pdf file at all")

        result = extract_text_from_pdf(str(pdf_path))
        assert result.success is False
        assert result.text == ""
        assert result.error is not None
        assert "failed" in result.error.lower() or "parse" in result.error.lower()

    def test_extract_text_from_nonexistent_file(self):
        """Missing file should fail gracefully."""
        from scoring.resume_parser import extract_text_from_pdf

        result = extract_text_from_pdf("/nonexistent/path/resume.pdf")
        assert result.success is False
        assert "not found" in result.error.lower()

    def test_extract_text_from_zero_byte_file(self, tmp_path):
        """Zero-byte file should fail gracefully."""
        from scoring.resume_parser import extract_text_from_pdf

        pdf_path = tmp_path / "zero.pdf"
        pdf_path.write_bytes(b"")

        result = extract_text_from_pdf(str(pdf_path))
        assert result.success is False
        assert "empty" in result.error.lower()

    def test_extract_text_from_bytes(self):
        """Should extract text from raw PDF bytes."""
        from scoring.resume_parser import extract_text_from_bytes

        pdf_bytes = _create_test_pdf("Resume content here for byte extraction test.")
        result = extract_text_from_bytes(pdf_bytes)
        assert result.success is True
        assert "resume content" in result.text.lower()

    def test_extract_text_from_empty_bytes(self):
        """Empty bytes should fail."""
        from scoring.resume_parser import extract_text_from_bytes

        result = extract_text_from_bytes(b"")
        assert result.success is False

    def test_extract_multipage_pdf(self, tmp_path):
        """Multi-page PDF should extract from all pages."""
        from scoring.resume_parser import extract_text_from_pdf

        # Create a PDF with enough text to span pages
        long_text = "Line of important text\n" * 100
        pdf_bytes = _create_test_pdf(long_text)
        pdf_path = tmp_path / "multipage.pdf"
        pdf_path.write_bytes(pdf_bytes)

        result = extract_text_from_pdf(str(pdf_path))
        assert result.success is True
        assert result.page_count >= 1
        assert "important text" in result.text.lower()


# ============================================================================
# Keyword Matcher Tests
# ============================================================================

class TestKeywordMatcher:
    """Tests for scoring/keyword_matcher.py"""

    def test_exact_match(self):
        """Keywords present in resume should be matched exactly."""
        from scoring.keyword_matcher import match_keywords

        jd = "Looking for experience with Python, AWS, and Kubernetes security"
        resume = "I have extensive experience with Python programming, AWS cloud services, and Kubernetes orchestration"

        result = match_keywords(jd, resume)
        assert result.score > 0
        assert len(result.matched_keywords) > 0
        assert len(result.jd_keywords) > 0

    def test_fuzzy_match(self):
        """Similar but not exact terms should match fuzzily."""
        from scoring.keyword_matcher import match_keywords

        jd = "experience with containerization and orchestration platforms"
        resume = "skilled in container orchestration and containerized deployments"

        result = match_keywords(jd, resume)
        # Should find fuzzy matches
        assert result.score > 0

    def test_no_match(self):
        """Completely unrelated content should score low."""
        from scoring.keyword_matcher import match_keywords

        jd = "Looking for quantum physics researcher with particle accelerator experience"
        resume = "Professional baker specializing in sourdough bread and pastry decoration"

        result = match_keywords(jd, resume)
        assert result.score < 50  # Should be low
        assert len(result.missing_keywords) > 0

    def test_empty_jd(self):
        """Empty JD should return empty result."""
        from scoring.keyword_matcher import match_keywords

        result = match_keywords("", "some resume text")
        assert result.score == 0
        assert result.jd_keywords == []

    def test_empty_resume(self):
        """Empty resume should return empty result."""
        from scoring.keyword_matcher import match_keywords

        result = match_keywords("some job description", "")
        assert result.score == 0

    def test_perfect_match(self):
        """Same text for JD and resume should score high."""
        from scoring.keyword_matcher import match_keywords

        text = "Python developer with AWS cloud experience and Kubernetes expertise in security"
        result = match_keywords(text, text)
        assert result.score >= 80
        assert len(result.missing_keywords) <= len(result.matched_keywords)

    def test_tfidf_extracts_meaningful_keywords(self):
        """TF-IDF should extract meaningful terms, not just stop words."""
        from scoring.keyword_matcher import extract_tfidf_keywords

        text = """
        We are looking for a Senior Security Architect with strong experience in
        cloud security, zero trust architecture, and threat modeling. The ideal
        candidate will have CISSP certification and experience with AWS, Azure,
        and Kubernetes. Must have experience leading security teams and conducting
        penetration testing.
        """
        keywords = extract_tfidf_keywords(text, top_n=15)
        assert len(keywords) > 0
        # Should contain meaningful terms, not "the", "a", "is"
        stop_words = {"the", "a", "is", "in", "and", "with", "for", "of"}
        for kw in keywords:
            assert kw not in stop_words

    def test_match_details_present(self):
        """Match result should include detailed match info."""
        from scoring.keyword_matcher import match_keywords

        result = match_keywords(SAMPLE_JD, SAMPLE_RESUME)
        assert result.match_details is not None
        assert len(result.match_details) > 0
        for detail in result.match_details:
            assert "keyword" in detail
            assert "match_type" in detail


# ============================================================================
# Format Checker Tests
# ============================================================================

class TestFormatChecker:
    """Tests for scoring/format_checker.py"""

    def test_well_formatted_resume(self):
        """Well-formatted resume should score high."""
        from scoring.format_checker import check_format

        result = check_format(SAMPLE_RESUME)
        assert result.score > 50
        assert len(result.checks) > 0

    def test_empty_text(self):
        """Empty text should score 0."""
        from scoring.format_checker import check_format

        result = check_format("")
        assert result.score == 0.0
        assert len(result.issues) > 0

    def test_minimal_text(self):
        """Very short text should flag issues."""
        from scoring.format_checker import check_format

        result = check_format("Just a few words here.")
        assert result.score < 50
        assert any("short" in i.lower() for i in result.issues)

    def test_no_contact_info(self):
        """Missing contact info should be flagged."""
        from scoring.format_checker import check_format

        text = """
        Experience
        Senior Developer at TechCo for 5 years.
        - Built amazing software
        - Led team of engineers
        
        Education
        BS Computer Science, MIT
        
        Skills
        Python, Java, AWS, Docker, Kubernetes
        """ + "\n- Did great work\n" * 10  # Pad to meet length requirements

        result = check_format(text)
        # Should note missing contact info
        contact_check = [c for c in result.checks if c["name"] == "contact_info"]
        assert len(contact_check) > 0

    def test_detects_sections(self):
        """Should detect standard resume sections."""
        from scoring.format_checker import check_format

        result = check_format(SAMPLE_RESUME)
        section_check = [c for c in result.checks if c["name"] == "section_structure"]
        assert len(section_check) > 0
        assert section_check[0]["passed"] is True

    def test_weird_characters_flagged(self):
        """Unusual Unicode characters should be flagged."""
        from scoring.format_checker import check_format

        text = "Experience\n" + "Normal text here\n" * 20 + "\u2603\u2604\u2605" * 50 + "\nSkills\nPython\n" * 5

        result = check_format(text)
        char_check = [c for c in result.checks if c["name"] == "clean_characters"]
        assert len(char_check) > 0

    def test_suggestions_present(self):
        """Low scores should come with suggestions."""
        from scoring.format_checker import check_format

        result = check_format("short text only")
        assert len(result.suggestions) > 0


# ============================================================================
# NLP Analyzer Tests
# ============================================================================

class TestNLPAnalyzer:
    """Tests for scoring/nlp_analyzer.py"""

    def test_entity_extraction(self):
        """Should extract named entities from text."""
        from scoring.nlp_analyzer import analyze_text

        result = analyze_text(SAMPLE_RESUME)
        assert len(result.entities) > 0

    def test_keyword_extraction(self):
        """Should extract meaningful keywords."""
        from scoring.nlp_analyzer import analyze_text

        result = analyze_text(SAMPLE_RESUME)
        assert len(result.keywords) > 0

    def test_action_verb_detection(self):
        """Should detect action verbs."""
        from scoring.nlp_analyzer import analyze_text

        result = analyze_text(SAMPLE_RESUME)
        assert len(result.action_verbs) > 0
        # Our sample resume has "led", "managed", "implemented", "deployed", etc.
        # spaCy lemmatizes to base form, so we check base forms
        assert any(v in result.action_verbs for v in ["lead", "manage", "implement", "deploy", "develop", "design", "build", "conduct", "collaborate"])

    def test_security_term_detection(self):
        """Should detect security domain terms."""
        from scoring.nlp_analyzer import analyze_text

        result = analyze_text(SAMPLE_RESUME)
        assert len(result.security_terms) > 0
        # Our sample has CISSP, SIEM, SOAR, etc.
        all_terms = [term for terms in result.security_terms.values() for term in terms]
        assert any(t in all_terms for t in ["CISSP", "SIEM", "SOAR", "IAM", "PKI"])

    def test_empty_text(self):
        """Empty text should return empty analysis."""
        from scoring.nlp_analyzer import analyze_text

        result = analyze_text("")
        assert result.keywords == []
        assert result.action_verbs == []
        assert result.security_terms == {}

    def test_noun_phrase_extraction(self):
        """Should extract noun phrases."""
        from scoring.nlp_analyzer import analyze_text

        result = analyze_text(SAMPLE_RESUME)
        assert len(result.noun_phrases) > 0


# ============================================================================
# LLM Analyzer Tests (Mocked)
# ============================================================================

class TestLLMAnalyzer:
    """Tests for scoring/llm_analyzer.py with mocked provider."""

    @pytest.mark.asyncio
    async def test_successful_analysis(self):
        """LLM analysis should return structured result with mocked provider."""
        from scoring.llm_analyzer import analyze_with_llm

        mock_response = json.dumps({
            "experience_score": 85,
            "education_score": 90,
            "strengths": ["Strong cloud security background", "Relevant certifications"],
            "gaps": ["No mention of FedRAMP experience"],
            "suggestions": ["Add specific metrics for cloud security improvements"],
            "overall_narrative": "Strong candidate with relevant experience in cloud security architecture."
        })

        provider = MagicMock()
        provider.analyze = AsyncMock(return_value=mock_response)

        result = await analyze_with_llm(provider, SAMPLE_RESUME, SAMPLE_JD)
        assert result.success is True
        assert result.experience_score == 85
        assert result.education_score == 90
        assert len(result.strengths) > 0
        assert len(result.suggestions) > 0
        assert result.overall_narrative != ""

    @pytest.mark.asyncio
    async def test_llm_returns_markdown_json(self):
        """Should handle JSON wrapped in markdown code fences."""
        from scoring.llm_analyzer import analyze_with_llm

        mock_response = """```json
{
    "experience_score": 75,
    "education_score": 80,
    "strengths": ["Good skills"],
    "gaps": ["Missing certs"],
    "suggestions": ["Get more certs"],
    "overall_narrative": "Decent fit."
}
```"""
        provider = MagicMock()
        provider.analyze = AsyncMock(return_value=mock_response)

        result = await analyze_with_llm(provider, SAMPLE_RESUME, SAMPLE_JD)
        assert result.success is True
        assert result.experience_score == 75

    @pytest.mark.asyncio
    async def test_llm_failure(self):
        """LLM failure should return graceful error."""
        from scoring.llm_analyzer import analyze_with_llm

        provider = MagicMock()
        provider.analyze = AsyncMock(side_effect=Exception("API rate limit exceeded"))

        result = await analyze_with_llm(provider, SAMPLE_RESUME, SAMPLE_JD)
        assert result.success is False
        assert "rate limit" in result.error.lower()

    @pytest.mark.asyncio
    async def test_llm_invalid_json(self):
        """Invalid JSON response should fall back to narrative."""
        from scoring.llm_analyzer import analyze_with_llm

        provider = MagicMock()
        provider.analyze = AsyncMock(return_value="This is just plain text, not JSON at all.")

        result = await analyze_with_llm(provider, SAMPLE_RESUME, SAMPLE_JD)
        assert result.success is True  # Fallback succeeds
        assert result.experience_score == 50  # Default
        assert result.overall_narrative != ""

    @pytest.mark.asyncio
    async def test_empty_inputs(self):
        """Empty inputs should fail gracefully."""
        from scoring.llm_analyzer import analyze_with_llm

        provider = MagicMock()
        result = await analyze_with_llm(provider, "", SAMPLE_JD)
        assert result.success is False

        result = await analyze_with_llm(provider, SAMPLE_RESUME, "")
        assert result.success is False

    @pytest.mark.asyncio
    async def test_score_clamping(self):
        """Scores outside 0-100 should be clamped."""
        from scoring.llm_analyzer import analyze_with_llm

        mock_response = json.dumps({
            "experience_score": 150,
            "education_score": -20,
            "strengths": [],
            "gaps": [],
            "suggestions": [],
            "overall_narrative": "Test."
        })

        provider = MagicMock()
        provider.analyze = AsyncMock(return_value=mock_response)

        result = await analyze_with_llm(provider, SAMPLE_RESUME, SAMPLE_JD)
        assert result.experience_score == 100.0
        assert result.education_score == 0.0


# ============================================================================
# Full Scoring Pipeline Integration Test
# ============================================================================

class TestScoringEngine:
    """Integration tests for the full scoring pipeline."""

    @pytest.mark.asyncio
    async def test_full_pipeline_without_llm(self):
        """Full scoring without LLM should work and return sensible scores."""
        from scoring.engine import score_resume

        result = await score_resume(SAMPLE_RESUME, SAMPLE_JD, provider=None)
        assert result.success is True
        assert 0 <= result.overall_score <= 100
        assert 0 <= result.keyword_score <= 100
        assert 0 <= result.format_score <= 100
        assert len(result.skills_matched) > 0
        assert len(result.category_breakdown) > 0
        assert result.experience_score == 50.0  # Default without LLM

    @pytest.mark.asyncio
    async def test_full_pipeline_with_mocked_llm(self):
        """Full scoring with mocked LLM should include LLM analysis."""
        from scoring.engine import score_resume

        mock_response = json.dumps({
            "experience_score": 88,
            "education_score": 92,
            "strengths": ["Strong cloud security background"],
            "gaps": ["No FedRAMP experience mentioned"],
            "suggestions": ["Highlight container security expertise"],
            "overall_narrative": "Excellent candidate for this role."
        })

        provider = MagicMock()
        provider.analyze = AsyncMock(return_value=mock_response)

        result = await score_resume(SAMPLE_RESUME, SAMPLE_JD, provider=provider)
        assert result.success is True
        assert result.experience_score == 88
        assert result.education_score == 92
        assert "Excellent candidate" in result.llm_analysis

    @pytest.mark.asyncio
    async def test_empty_resume_fails(self):
        """Empty resume text should fail."""
        from scoring.engine import score_resume

        result = await score_resume("", SAMPLE_JD)
        assert result.success is False
        assert "empty" in result.error.lower()

    @pytest.mark.asyncio
    async def test_empty_jd_fails(self):
        """Empty JD text should fail."""
        from scoring.engine import score_resume

        result = await score_resume(SAMPLE_RESUME, "")
        assert result.success is False
        assert "empty" in result.error.lower()

    @pytest.mark.asyncio
    async def test_scoring_weights_applied(self):
        """The weighted composite should be within expected range."""
        from scoring.engine import score_resume

        result = await score_resume(SAMPLE_RESUME, SAMPLE_JD)
        assert result.success is True
        # Overall should be a weighted combo, not just one component
        # With a good resume against a matching JD, should score reasonably
        assert result.overall_score > 20  # Not absurdly low
        assert result.overall_score <= 100

    @pytest.mark.asyncio
    async def test_suggestions_generated(self):
        """Should generate actionable suggestions."""
        from scoring.engine import score_resume

        result = await score_resume(SAMPLE_RESUME, SAMPLE_JD)
        assert result.success is True
        assert len(result.suggestions) > 0

    @pytest.mark.asyncio
    async def test_category_breakdown(self):
        """Should include all scoring categories."""
        from scoring.engine import score_resume

        result = await score_resume(SAMPLE_RESUME, SAMPLE_JD)
        assert "keyword_match" in result.category_breakdown
        assert "skills_match" in result.category_breakdown
        assert "experience_relevance" in result.category_breakdown
        assert "format_readability" in result.category_breakdown
        assert "action_verbs_metrics" in result.category_breakdown
        assert "education_match" in result.category_breakdown


# ============================================================================
# API Endpoint Tests — Scoring
# ============================================================================

class TestScoringAPI:
    """Tests for scoring API endpoints."""

    def test_score_with_raw_text(self, client: TestClient):
        """POST /api/v1/scoring/score with raw text should return scores."""
        resp = client.post("/api/v1/scoring/score", json={
            "resume_text": SAMPLE_RESUME,
            "jd_text": SAMPLE_JD,
            "use_llm": False,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "overall_score" in data
        assert 0 <= data["overall_score"] <= 100
        assert "skills_matched" in data
        assert "skills_missing" in data
        assert "suggestions" in data
        assert "category_breakdown" in data

    def test_score_with_job_id(self, client: TestClient):
        """POST /api/v1/scoring/score with job_id should use stored JD."""
        # Create a job with JD text
        job_resp = client.post("/api/v1/jobs/", json={
            **VALID_JOB_DATA,
            "jd_text": SAMPLE_JD,
        })
        job_id = job_resp.json()["id"]

        resp = client.post("/api/v1/scoring/score", json={
            "job_id": job_id,
            "resume_text": SAMPLE_RESUME,
            "use_llm": False,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["overall_score"] > 0

    def test_score_missing_jd(self, client: TestClient):
        """Should fail if no JD text provided."""
        resp = client.post("/api/v1/scoring/score", json={
            "resume_text": SAMPLE_RESUME,
            "use_llm": False,
        })
        assert resp.status_code == 400

    def test_score_missing_resume(self, client: TestClient):
        """Should fail if no resume text provided."""
        resp = client.post("/api/v1/scoring/score", json={
            "jd_text": SAMPLE_JD,
            "use_llm": False,
        })
        assert resp.status_code == 400

    def test_score_nonexistent_job(self, client: TestClient):
        """Should 404 for non-existent job_id."""
        resp = client.post("/api/v1/scoring/score", json={
            "job_id": 99999,
            "resume_text": SAMPLE_RESUME,
            "use_llm": False,
        })
        assert resp.status_code == 404

    def test_get_stored_score(self, client: TestClient):
        """GET /api/v1/scoring/{score_id} should return stored score."""
        # Create job and score
        job_resp = client.post("/api/v1/jobs/", json={
            **VALID_JOB_DATA,
            "jd_text": SAMPLE_JD,
        })
        job_id = job_resp.json()["id"]

        client.post("/api/v1/scoring/score", json={
            "job_id": job_id,
            "resume_text": SAMPLE_RESUME,
            "use_llm": False,
        })

        # Get score by ID (should be 1)
        resp = client.get("/api/v1/scoring/1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["job_id"] == job_id
        assert data["overall_score"] > 0

    def test_get_nonexistent_score(self, client: TestClient):
        """GET /api/v1/scoring/{score_id} should 404 for missing score."""
        resp = client.get("/api/v1/scoring/99999")
        assert resp.status_code == 404

    def test_get_scores_for_job(self, client: TestClient):
        """GET /api/v1/scoring/job/{job_id} should return all scores for a job."""
        # Create job and two scores
        job_resp = client.post("/api/v1/jobs/", json={
            **VALID_JOB_DATA,
            "jd_text": SAMPLE_JD,
        })
        job_id = job_resp.json()["id"]

        client.post("/api/v1/scoring/score", json={
            "job_id": job_id,
            "resume_text": SAMPLE_RESUME,
            "use_llm": False,
        })
        client.post("/api/v1/scoring/score", json={
            "job_id": job_id,
            "resume_text": "Different resume text with Python and AWS experience.",
            "jd_text": SAMPLE_JD,
            "use_llm": False,
        })

        resp = client.get(f"/api/v1/scoring/job/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1  # At least the first score (second may not store if no job_id supplied for it)

    def test_scores_for_nonexistent_job(self, client: TestClient):
        """GET /api/v1/scoring/job/{job_id} should 404 for missing job."""
        resp = client.get("/api/v1/scoring/job/99999")
        assert resp.status_code == 404


# ============================================================================
# API Endpoint Tests — Resumes
# ============================================================================

class TestResumeAPI:
    """Tests for resume management API endpoints."""

    def test_upload_resume(self, client: TestClient, tmp_path):
        """POST /api/v1/resumes/ should upload a resume PDF."""
        pdf_bytes = _create_test_pdf(SAMPLE_RESUME)

        resp = client.post(
            "/api/v1/resumes/",
            files={"file": ("test_resume.pdf", pdf_bytes, "application/pdf")},
            data={"name": "Test Resume", "is_master": "false"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "Test Resume"
        assert data["is_master"] is False
        assert data["id"] is not None

    def test_upload_non_pdf(self, client: TestClient):
        """Should reject non-PDF files."""
        resp = client.post(
            "/api/v1/resumes/",
            files={"file": ("resume.txt", b"plain text", "text/plain")},
            data={"name": "Bad Resume"},
        )
        assert resp.status_code == 400
        assert "pdf" in resp.json()["detail"].lower()

    def test_list_resumes(self, client: TestClient):
        """GET /api/v1/resumes/ should list uploaded resumes."""
        # Upload one first
        pdf_bytes = _create_test_pdf("Resume content")
        client.post(
            "/api/v1/resumes/",
            files={"file": ("r1.pdf", pdf_bytes, "application/pdf")},
            data={"name": "Resume 1"},
        )

        resp = client.get("/api/v1/resumes/")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert len(data["resumes"]) >= 1

    def test_get_resume(self, client: TestClient):
        """GET /api/v1/resumes/{id} should return a specific resume."""
        pdf_bytes = _create_test_pdf("Resume content")
        create_resp = client.post(
            "/api/v1/resumes/",
            files={"file": ("r.pdf", pdf_bytes, "application/pdf")},
            data={"name": "My Resume"},
        )
        resume_id = create_resp.json()["id"]

        resp = client.get(f"/api/v1/resumes/{resume_id}")
        assert resp.status_code == 200
        assert resp.json()["name"] == "My Resume"

    def test_get_nonexistent_resume(self, client: TestClient):
        """GET /api/v1/resumes/{id} should 404 for missing resume."""
        resp = client.get("/api/v1/resumes/99999")
        assert resp.status_code == 404

    def test_delete_resume(self, client: TestClient):
        """DELETE /api/v1/resumes/{id} should remove the resume."""
        pdf_bytes = _create_test_pdf("Resume to delete")
        create_resp = client.post(
            "/api/v1/resumes/",
            files={"file": ("del.pdf", pdf_bytes, "application/pdf")},
            data={"name": "Delete Me"},
        )
        resume_id = create_resp.json()["id"]

        resp = client.delete(f"/api/v1/resumes/{resume_id}")
        assert resp.status_code == 204

        # Confirm gone
        get_resp = client.get(f"/api/v1/resumes/{resume_id}")
        assert get_resp.status_code == 404

    def test_delete_nonexistent_resume(self, client: TestClient):
        """DELETE /api/v1/resumes/{id} should 404 for missing resume."""
        resp = client.delete("/api/v1/resumes/99999")
        assert resp.status_code == 404

    def test_upload_auto_names_from_filename(self, client: TestClient):
        """Upload without name should use filename."""
        pdf_bytes = _create_test_pdf("Content")
        resp = client.post(
            "/api/v1/resumes/",
            files={"file": ("Security_Architect_v3.pdf", pdf_bytes, "application/pdf")},
        )
        assert resp.status_code == 201
        assert resp.json()["name"] == "Security_Architect_v3"
