"""TF-IDF keyword extraction and fuzzy matching for JD vs resume."""

from dataclasses import dataclass, field

from sklearn.feature_extraction.text import TfidfVectorizer
from rapidfuzz import fuzz


@dataclass
class KeywordMatchResult:
    """Result of keyword matching between JD and resume."""
    jd_keywords: list[str] = field(default_factory=list)
    matched_keywords: list[str] = field(default_factory=list)
    missing_keywords: list[str] = field(default_factory=list)
    score: float = 0.0  # 0-100
    match_details: list[dict] = field(default_factory=list)


# Default fuzzy match threshold
FUZZY_THRESHOLD = 85


def extract_tfidf_keywords(text: str, top_n: int = 30) -> list[str]:
    """Extract top keywords from text using TF-IDF.

    Breaks the text into sentences/chunks, computes TF-IDF, and returns
    the top_n highest-scored terms.

    Args:
        text: Input text (typically a job description).
        top_n: Number of top keywords to return.

    Returns:
        List of top keywords sorted by TF-IDF score.
    """
    if not text or not text.strip():
        return []

    # Split into sentences for TF-IDF (needs multiple "documents")
    sentences = [s.strip() for s in text.replace("\n", ". ").split(". ") if s.strip()]
    if not sentences:
        return []

    # If only one sentence, split on commas or create overlapping chunks
    if len(sentences) == 1:
        words = text.split()
        chunk_size = max(5, len(words) // 3)
        sentences = [
            " ".join(words[i : i + chunk_size])
            for i in range(0, len(words), max(1, chunk_size // 2))
        ]

    try:
        vectorizer = TfidfVectorizer(
            stop_words="english",
            max_features=200,
            ngram_range=(1, 2),  # Unigrams and bigrams
            min_df=1,
            token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z+#.-]{1,}\b",  # Allow tech terms like C++, C#, .NET
        )
        tfidf_matrix = vectorizer.fit_transform(sentences)
    except ValueError:
        # Edge case: all stop words or empty after processing
        return []

    feature_names = vectorizer.get_feature_names_out()
    # Sum TF-IDF scores across all sentences for each term
    scores = tfidf_matrix.sum(axis=0).A1
    scored_terms = sorted(zip(feature_names, scores), key=lambda x: x[1], reverse=True)

    return [term for term, _score in scored_terms[:top_n]]


def match_keywords(
    jd_text: str,
    resume_text: str,
    top_n: int = 30,
    fuzzy_threshold: int = FUZZY_THRESHOLD,
) -> KeywordMatchResult:
    """Match JD keywords against resume text using exact + fuzzy matching.

    Process:
    1. Extract top keywords from JD using TF-IDF
    2. For each keyword, check exact match in resume
    3. If no exact match, try fuzzy matching (≥threshold)
    4. Compute match score (0-100)

    Args:
        jd_text: Job description text.
        resume_text: Resume text.
        top_n: Number of JD keywords to extract.
        fuzzy_threshold: Minimum fuzzy match score (0-100).

    Returns:
        KeywordMatchResult with matched/missing keywords and score.
    """
    if not jd_text or not resume_text:
        return KeywordMatchResult()

    jd_keywords = extract_tfidf_keywords(jd_text, top_n=top_n)
    if not jd_keywords:
        return KeywordMatchResult()

    resume_lower = resume_text.lower()
    # Also build a set of resume words for fuzzy matching
    resume_words = set(resume_lower.split())

    matched = []
    missing = []
    details = []

    for kw in jd_keywords:
        kw_lower = kw.lower()

        # 1. Exact substring match
        if kw_lower in resume_lower:
            matched.append(kw)
            details.append({"keyword": kw, "match_type": "exact", "score": 100})
            continue

        # 2. Fuzzy match against resume words / phrases
        best_score = 0
        best_match = ""
        for rw in resume_words:
            ratio = fuzz.ratio(kw_lower, rw)
            if ratio > best_score:
                best_score = ratio
                best_match = rw

        # Also try partial ratio for multi-word keywords
        partial = fuzz.partial_ratio(kw_lower, resume_lower)
        if partial > best_score:
            best_score = partial
            best_match = f"(partial match in text)"

        if best_score >= fuzzy_threshold:
            matched.append(kw)
            details.append({
                "keyword": kw,
                "match_type": "fuzzy",
                "score": best_score,
                "matched_with": best_match,
            })
        else:
            missing.append(kw)
            details.append({
                "keyword": kw,
                "match_type": "none",
                "score": best_score,
                "best_candidate": best_match if best_score > 0 else None,
            })

    # Score: percentage of keywords matched
    score = (len(matched) / len(jd_keywords) * 100) if jd_keywords else 0.0

    return KeywordMatchResult(
        jd_keywords=jd_keywords,
        matched_keywords=matched,
        missing_keywords=missing,
        score=round(score, 1),
        match_details=details,
    )
