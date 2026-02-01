"""ATS format compliance checker for resumes."""

import re
from dataclasses import dataclass, field


@dataclass
class FormatCheckResult:
    """Result of ATS format compliance check."""
    score: float = 0.0  # 0-100
    checks: list[dict] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


# Expected resume sections (case-insensitive)
EXPECTED_SECTIONS = [
    "experience",
    "education",
    "skills",
    "summary",
    "objective",
    "work history",
    "professional experience",
    "technical skills",
    "certifications",
    "projects",
    "qualifications",
]


def check_format(text: str) -> FormatCheckResult:
    """Check resume text for ATS format compliance.

    Evaluates:
    1. Text extractability (is there meaningful text?)
    2. Section structure (common resume sections present?)
    3. Character cleanliness (no weird Unicode, boxes, etc.)
    4. Line structure (reasonable line lengths, not a wall of text)
    5. Contact info presence (email, phone)
    6. Length appropriateness

    Args:
        text: Extracted resume text.

    Returns:
        FormatCheckResult with score, checks, issues, and suggestions.
    """
    if not text or not text.strip():
        return FormatCheckResult(
            score=0.0,
            checks=[{"name": "has_text", "passed": False, "weight": 30}],
            issues=["No text could be extracted from the resume"],
            suggestions=["Ensure the resume is a text-based PDF, not a scanned image"],
        )

    checks = []
    issues = []
    suggestions = []
    total_weight = 0
    earned_weight = 0

    # 1. Text length check (weight: 15)
    weight = 15
    total_weight += weight
    word_count = len(text.split())
    if word_count >= 100:
        earned_weight += weight
        checks.append({"name": "sufficient_text", "passed": True, "weight": weight, "detail": f"{word_count} words"})
    elif word_count >= 50:
        earned_weight += weight * 0.5
        checks.append({"name": "sufficient_text", "passed": False, "weight": weight, "detail": f"{word_count} words (thin)"})
        issues.append(f"Resume is short ({word_count} words)")
        suggestions.append("Consider adding more detail to your experience descriptions")
    else:
        checks.append({"name": "sufficient_text", "passed": False, "weight": weight, "detail": f"{word_count} words (very short)"})
        issues.append(f"Resume is very short ({word_count} words)")
        suggestions.append("Resume appears to have very little content — ensure PDF text extraction is working")

    # 2. Section detection (weight: 25)
    weight = 25
    total_weight += weight
    text_lower = text.lower()
    found_sections = []
    for section in EXPECTED_SECTIONS:
        # Look for section headers: line starts with the section name or it appears prominently
        pattern = r'(?:^|\n)\s*' + re.escape(section) + r'\b'
        if re.search(pattern, text_lower):
            found_sections.append(section)

    if len(found_sections) >= 3:
        earned_weight += weight
        checks.append({"name": "section_structure", "passed": True, "weight": weight, "detail": f"Found: {', '.join(found_sections)}"})
    elif len(found_sections) >= 1:
        earned_weight += weight * 0.5
        checks.append({"name": "section_structure", "passed": False, "weight": weight, "detail": f"Found: {', '.join(found_sections)}"})
        issues.append("Few standard resume sections detected")
        suggestions.append("Use clear section headers like 'Experience', 'Education', 'Skills'")
    else:
        checks.append({"name": "section_structure", "passed": False, "weight": weight, "detail": "No standard sections found"})
        issues.append("No standard resume sections detected")
        suggestions.append("Add clear section headers (Experience, Education, Skills, etc.) for ATS readability")

    # 3. Character cleanliness (weight: 20)
    weight = 20
    total_weight += weight
    # Check for problematic characters that ATS systems struggle with
    weird_chars = re.findall(r'[^\x00-\x7F\u00C0-\u00FF\u2013\u2014\u2018\u2019\u201C\u201D\u2022\u2026]', text)
    weird_ratio = len(weird_chars) / max(len(text), 1)
    if weird_ratio < 0.01:
        earned_weight += weight
        checks.append({"name": "clean_characters", "passed": True, "weight": weight})
    elif weird_ratio < 0.05:
        earned_weight += weight * 0.5
        checks.append({"name": "clean_characters", "passed": False, "weight": weight, "detail": f"{len(weird_chars)} unusual characters"})
        issues.append("Some unusual characters detected")
        suggestions.append("Replace special Unicode characters with standard ASCII equivalents")
    else:
        checks.append({"name": "clean_characters", "passed": False, "weight": weight, "detail": f"{len(weird_chars)} unusual characters ({weird_ratio:.1%} of text)"})
        issues.append("Many unusual characters — ATS may misread content")
        suggestions.append("Recreate resume using standard fonts and avoid copy-pasting from formatted sources")

    # 4. Contact info (weight: 15)
    weight = 15
    total_weight += weight
    has_email = bool(re.search(r'[\w.+-]+@[\w-]+\.[\w.-]+', text))
    has_phone = bool(re.search(r'[\(]?\d{3}[\)\s.-]?\s*\d{3}[\s.-]?\d{4}', text))
    if has_email and has_phone:
        earned_weight += weight
        checks.append({"name": "contact_info", "passed": True, "weight": weight, "detail": "Email and phone found"})
    elif has_email or has_phone:
        earned_weight += weight * 0.7
        found = "email" if has_email else "phone"
        missing = "phone" if has_email else "email"
        checks.append({"name": "contact_info", "passed": False, "weight": weight, "detail": f"Found {found}, missing {missing}"})
        suggestions.append(f"Add your {missing} number to the resume header")
    else:
        checks.append({"name": "contact_info", "passed": False, "weight": weight})
        issues.append("No contact information (email/phone) detected")
        suggestions.append("Include email and phone at the top of your resume")

    # 5. Line structure (weight: 15)
    weight = 15
    total_weight += weight
    lines = text.split("\n")
    non_empty_lines = [l for l in lines if l.strip()]
    avg_line_length = sum(len(l) for l in non_empty_lines) / max(len(non_empty_lines), 1)
    if 20 < avg_line_length < 200 and len(non_empty_lines) > 10:
        earned_weight += weight
        checks.append({"name": "line_structure", "passed": True, "weight": weight, "detail": f"{len(non_empty_lines)} lines, avg {avg_line_length:.0f} chars"})
    elif len(non_empty_lines) > 5:
        earned_weight += weight * 0.5
        checks.append({"name": "line_structure", "passed": False, "weight": weight, "detail": f"{len(non_empty_lines)} lines, avg {avg_line_length:.0f} chars"})
        issues.append("Line structure could be improved")
        suggestions.append("Use consistent formatting with clear line breaks between sections")
    else:
        checks.append({"name": "line_structure", "passed": False, "weight": weight})
        issues.append("Very few lines detected — text may not be properly formatted")
        suggestions.append("Ensure the PDF uses a standard, ATS-friendly layout")

    # 6. Bullet points / quantified achievements (weight: 10)
    weight = 10
    total_weight += weight
    bullet_patterns = re.findall(r'(?:^|\n)\s*[\u2022•\-\*]\s+', text)
    number_patterns = re.findall(r'\d+[%$KkMm]|\$\d+|\d+\s*(?:percent|years?|months?|team|people|clients?)', text, re.IGNORECASE)
    if len(bullet_patterns) >= 5 and len(number_patterns) >= 2:
        earned_weight += weight
        checks.append({"name": "achievements", "passed": True, "weight": weight, "detail": f"{len(bullet_patterns)} bullets, {len(number_patterns)} metrics"})
    elif len(bullet_patterns) >= 2 or len(number_patterns) >= 1:
        earned_weight += weight * 0.5
        checks.append({"name": "achievements", "passed": False, "weight": weight})
        if len(number_patterns) < 2:
            suggestions.append("Add more quantified achievements (numbers, percentages, metrics)")
        if len(bullet_patterns) < 5:
            suggestions.append("Use bullet points to list accomplishments for better ATS parsing")
    else:
        checks.append({"name": "achievements", "passed": False, "weight": weight})
        issues.append("No bullet points or quantified achievements detected")
        suggestions.append("Use bullet points with quantified metrics (e.g., 'Reduced incidents by 40%')")

    # Calculate final score
    score = (earned_weight / total_weight * 100) if total_weight > 0 else 0.0

    return FormatCheckResult(
        score=round(score, 1),
        checks=checks,
        issues=issues,
        suggestions=suggestions,
    )
