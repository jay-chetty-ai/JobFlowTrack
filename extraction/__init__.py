"""URL extraction module for auto-filling job application forms.

This module provides functionality to:
1. Fetch job posting content from URLs
2. Extract structured job data using LLMs
3. Detect job sources from URL domains
"""

from extraction.fetcher import fetch_job_page, JobPageContent
from extraction.extractor import extract_job_data, ExtractedJobData, ExtractionResult
from extraction.source_detector import detect_job_source

__all__ = [
    "fetch_job_page",
    "JobPageContent", 
    "extract_job_data",
    "ExtractedJobData",
    "ExtractionResult",
    "detect_job_source",
]