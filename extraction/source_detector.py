"""URL domain → JobSource enum mapping."""

import logging
from urllib.parse import urlparse
from typing import Optional

logger = logging.getLogger("jobflowtrack.extraction.source_detector")

# Domain to source mapping based on PLAN2.md specification
DOMAIN_SOURCE_MAP = {
    # Major job boards
    "linkedin.com": "linkedin",
    "www.linkedin.com": "linkedin",
    "jobs.linkedin.com": "linkedin",
    
    "indeed.com": "indeed", 
    "www.indeed.com": "indeed",
    
    # ATS platforms (all map to company_website)
    "greenhouse.io": "company_website",
    "boards.greenhouse.io": "company_website",
    
    "lever.co": "company_website",
    "jobs.lever.co": "company_website",
    
    "ashbyhq.com": "company_website",
    "jobs.ashbyhq.com": "company_website",
    
    "workday.com": "company_website",
    "myworkdayjobs.com": "company_website",
    
    # Major company career sites
    "metacareers.com": "company_website",
    "www.metacareers.com": "company_website",
    
    # Common ATS subdomains pattern
    # These will be matched by the subdomain logic
}


def detect_job_source(url: str) -> str:
    """Detect job source from URL domain.
    
    Maps URL domains to JobSource enum values based on known patterns.
    
    Args:
        url: Job posting URL
        
    Returns:
        Source string: 'linkedin', 'indeed', 'company_website', or 'other'
    """
    if not url:
        logger.debug("Empty URL provided, returning 'other'")
        return "other"
    
    try:
        parsed = urlparse(url.lower())
        domain = parsed.netloc
        
        if not domain:
            logger.warning(f"Could not parse domain from URL: {url}")
            return "other"
        
        logger.debug(f"Detecting source for domain: {domain}")
        
        # Direct domain match
        if domain in DOMAIN_SOURCE_MAP:
            source = DOMAIN_SOURCE_MAP[domain]
            logger.debug(f"Direct match: {domain} → {source}")
            return source
        
        # Subdomain matching for common patterns
        source = _match_subdomain_patterns(domain)
        if source:
            logger.debug(f"Subdomain match: {domain} → {source}")
            return source
        
        # Check if it's likely a company careers page (only for HTTP/HTTPS)
        if parsed.scheme in ["http", "https"] and _is_company_careers_page(domain, parsed.path):
            logger.debug(f"Company careers page detected: {domain}")
            return "company_website"
        
        # Default fallback
        logger.debug(f"No pattern match for {domain}, defaulting to 'other'")
        return "other"
        
    except Exception as e:
        logger.error(f"Error parsing URL {url}: {e}")
        return "other"


def _match_subdomain_patterns(domain: str) -> Optional[str]:
    """Check for subdomain patterns that indicate specific sources.
    
    Args:
        domain: Full domain to check
        
    Returns:
        Matched source or None
    """
    # LinkedIn patterns
    if any(pattern in domain for pattern in ["linkedin.com", "linkedin."]):
        return "linkedin"
    
    # Indeed patterns
    if any(pattern in domain for pattern in ["indeed.com", "indeed."]):
        return "indeed"
    
    # ATS platform patterns (all → company_website)
    ats_patterns = [
        "greenhouse.io",
        "greenhouse.",
        "lever.co", 
        "lever.",
        "ashbyhq.com",
        "ashby.",
        "workday.com",
        "workday.",
        "myworkdayjobs.com",
        "bamboohr.com",
        "bamboohr.",
        "icims.com",
        "icims.",
        "smartrecruiters.com",
        "smartrecruiters.",
        "jobvite.com",
        "jobvite.",
        "breezy.hr",
        "breezy.",
        "recruitee.com",
        "recruitee.",
    ]
    
    for pattern in ats_patterns:
        if pattern in domain:
            return "company_website"
    
    return None


def _is_company_careers_page(domain: str, path: str) -> bool:
    """Detect if URL appears to be a company careers page.
    
    Args:
        domain: Domain name
        path: URL path
        
    Returns:
        True if likely a company careers page
    """
    # Must have a valid domain with at least a TLD
    if not domain or "." not in domain:
        return False
    
    # Common careers page indicators in domain
    careers_domains = [
        "careers.",
        "jobs.",
        "talent.",
        "apply.",
        "opportunities.",
        "recruiting.",
    ]
    
    for pattern in careers_domains:
        if domain.startswith(pattern):
            return True
    
    # Also check if "career" appears anywhere in the domain (e.g., metacareers.com)
    if "career" in domain:
        return True
    
    # Common careers page indicators in path (must start with /)
    careers_paths = [
        "/careers",
        "/jobs", 
        "/opportunities",
        "/talent",
        "/apply",
        "/recruiting",
        "/job/",  # Match /job/ but not /job.txt
        "/position",
        "/opening",
        "/hiring",
        "/employment",
    ]
    
    # Only check path patterns if we have a valid path and HTTP/HTTPS scheme
    if path and path.startswith("/"):
        for pattern in careers_paths:
            if pattern.lower() in path.lower():
                return True
        
        # Special case: /job at end of path (without extension)
        if path.lower() in ["/job", "/jobs"]:
            return True
    
    return False


def get_supported_sources() -> list[str]:
    """Get list of all supported job sources.
    
    Returns:
        List of valid JobSource enum values
    """
    return ["company_website", "linkedin", "recruiter", "referral", "indeed", "other"]


def is_supported_source(source: str) -> bool:
    """Check if a source string is valid.
    
    Args:
        source: Source string to validate
        
    Returns:
        True if source is valid
    """
    return source in get_supported_sources()