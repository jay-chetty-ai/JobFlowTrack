"""spaCy NLP pipeline for resume/JD analysis."""

import json
import os
import re
from dataclasses import dataclass, field

import spacy

# Load spaCy model (prefer sm for speed, fall back gracefully)
_nlp = None


def _get_nlp():
    """Lazy-load spaCy model."""
    global _nlp
    if _nlp is None:
        for model in ("en_core_web_sm", "en_core_web_md", "en_core_web_lg"):
            try:
                _nlp = spacy.load(model)
                break
            except OSError:
                continue
        if _nlp is None:
            raise RuntimeError(
                "No spaCy English model found. Install one: python -m spacy download en_core_web_sm"
            )
    return _nlp


# Security keywords loaded from config
_security_keywords: dict | None = None


def _get_security_keywords() -> dict:
    """Load security domain keywords from config."""
    global _security_keywords
    if _security_keywords is None:
        config_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "config",
            "security_keywords.json",
        )
        try:
            with open(config_path) as f:
                _security_keywords = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            _security_keywords = {
                "certifications": [],
                "frameworks": [],
                "technologies": [],
                "concepts": [],
                "cloud": [],
            }
    return _security_keywords


@dataclass
class NLPAnalysis:
    """Result of NLP analysis on text."""
    entities: dict[str, list[str]] = field(default_factory=dict)
    keywords: list[str] = field(default_factory=list)
    action_verbs: list[str] = field(default_factory=list)
    security_terms: dict[str, list[str]] = field(default_factory=dict)
    noun_phrases: list[str] = field(default_factory=list)


# Common action verbs in resumes (lemmatized base forms for spaCy matching)
ACTION_VERBS = {
    "lead", "manage", "develop", "design", "implement", "create",
    "build", "deploy", "architect", "establish", "launch", "drive",
    "improve", "optimize", "reduce", "increase", "deliver", "secure",
    "automate", "configure", "monitor", "analyze", "assess",
    "investigate", "remediate", "mitigate", "conduct", "coordinate",
    "mentor", "train", "present", "author", "collaborate",
    "engineer", "integrate", "migrate", "orchestrate", "spearhead",
    "transform", "streamline", "consolidate", "identify", "resolve",
    "negotiate", "evaluate", "maintain", "support", "administer",
}


def analyze_text(text: str) -> NLPAnalysis:
    """Run full NLP analysis on text.

    Performs:
    - Named Entity Recognition (skills, orgs, degrees)
    - Keyword extraction (nouns/noun phrases)
    - POS tagging for action verbs
    - Security domain keyword detection

    Args:
        text: The text to analyze (resume or JD).

    Returns:
        NLPAnalysis with extracted entities, keywords, verbs, security terms.
    """
    if not text or not text.strip():
        return NLPAnalysis()

    nlp = _get_nlp()
    # Process with reasonable max length
    doc = nlp(text[:100000])

    # Named Entity Recognition
    entities: dict[str, list[str]] = {}
    for ent in doc.ents:
        label = ent.label_
        value = ent.text.strip()
        if label not in entities:
            entities[label] = []
        if value not in entities[label]:
            entities[label].append(value)

    # Keyword extraction: significant nouns and noun phrases
    keywords = []
    seen = set()
    for token in doc:
        if (
            token.pos_ in ("NOUN", "PROPN")
            and not token.is_stop
            and not token.is_punct
            and len(token.text) > 2
        ):
            word = token.lemma_.lower()
            if word not in seen:
                seen.add(word)
                keywords.append(word)

    # Noun phrases
    noun_phrases = []
    np_seen = set()
    for chunk in doc.noun_chunks:
        phrase = chunk.text.strip().lower()
        if len(phrase) > 3 and phrase not in np_seen:
            np_seen.add(phrase)
            noun_phrases.append(phrase)

    # Action verbs via POS tagging
    action_verbs = []
    verb_seen = set()
    for token in doc:
        if token.pos_ == "VERB":
            lemma = token.lemma_.lower()
            if lemma in ACTION_VERBS and lemma not in verb_seen:
                verb_seen.add(lemma)
                action_verbs.append(lemma)

    # Security domain term detection
    security_terms = _find_security_terms(text)

    return NLPAnalysis(
        entities=entities,
        keywords=keywords,
        action_verbs=action_verbs,
        security_terms=security_terms,
        noun_phrases=noun_phrases,
    )


def _find_security_terms(text: str) -> dict[str, list[str]]:
    """Find security domain keywords in text.

    Args:
        text: Text to search.

    Returns:
        Dict mapping category to list of found terms.
    """
    sec_kw = _get_security_keywords()
    text_upper = text.upper()
    text_lower = text.lower()

    found: dict[str, list[str]] = {}
    for category, terms in sec_kw.items():
        matches = []
        for term in terms:
            # Case-insensitive search using regex word boundaries where appropriate
            if term.isupper() and len(term) <= 6:
                # Acronyms: exact case match with word boundaries
                if re.search(r'\b' + re.escape(term) + r'\b', text):
                    matches.append(term)
            else:
                # Longer terms: case-insensitive
                if term.lower() in text_lower:
                    matches.append(term)
        if matches:
            found[category] = matches

    return found
