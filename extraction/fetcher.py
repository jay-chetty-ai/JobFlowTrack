"""URL fetching + HTML-to-text conversion via httpx + BeautifulSoup4."""

import logging
from dataclasses import dataclass
from typing import Optional

import httpx
from bs4 import BeautifulSoup

from config.settings import get_settings

logger = logging.getLogger("jobhawk.extraction.fetcher")


@dataclass
class JobPageContent:
    """Content extracted from a job posting page."""
    text: str
    title: Optional[str] = None
    url: str = ""
    success: bool = True
    error: Optional[str] = None
    truncated: bool = False


async def fetch_job_page(url: str) -> JobPageContent:
    """Fetch and extract meaningful text from a job posting URL.
    
    Args:
        url: Job posting URL to fetch.
        
    Returns:
        JobPageContent with extracted text and metadata.
    """
    settings = get_settings()
    
    if not url or not url.startswith(("http://", "https://")):
        return JobPageContent(
            text="",
            url=url,
            success=False,
            error="Invalid URL format. Must start with http:// or https://"
        )
    
    headers = {
        "User-Agent": settings.extract_user_agent,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Accept-Encoding": "gzip, deflate",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    }
    
    try:
        logger.info(f"Fetching URL: {url}")
        
        async with httpx.AsyncClient(
            timeout=settings.extract_timeout,
            follow_redirects=True,
            headers=headers
        ) as client:
            response = await client.get(url)
            response.raise_for_status()
            
            # Check content type
            content_type = response.headers.get("content-type", "").lower()
            if not any(html_type in content_type for html_type in ["text/html", "application/xhtml"]):
                return JobPageContent(
                    text="",
                    url=url,
                    success=False,
                    error=f"URL does not appear to be an HTML page (content-type: {content_type})"
                )
            
            # Parse HTML
            soup = BeautifulSoup(response.content, "lxml")
            
            # Extract title
            title = None
            title_tag = soup.find("title")
            if title_tag:
                title = title_tag.get_text().strip()
            
            # Extract meaningful text content
            text = _extract_job_content(soup)
            
            # Check if content was truncated
            truncated = len(text) >= settings.extract_max_chars
            if truncated:
                text = text[:settings.extract_max_chars]
                logger.warning(f"Content truncated to {settings.extract_max_chars} characters")
            
            if not text.strip():
                return JobPageContent(
                    text="",
                    title=title,
                    url=url,
                    success=False,
                    error="No meaningful text content found on page. It may require JavaScript to render — try a direct job board link."
                )
            
            logger.info(f"Successfully extracted {len(text)} characters from {url}")
            
            return JobPageContent(
                text=text,
                title=title,
                url=url,
                success=True,
                truncated=truncated
            )
            
    except httpx.TimeoutException:
        logger.error(f"Timeout fetching {url}")
        return JobPageContent(
            text="",
            url=url,
            success=False,
            error=f"Timeout after {settings.extract_timeout} seconds"
        )
    
    except httpx.HTTPStatusError as e:
        status = e.response.status_code
        logger.error(f"HTTP error fetching {url}: {status}")
        hint = ""
        if status in (400, 401, 403):
            hint = " URL may require authentication — try a direct public job board link."
        elif status == 429:
            hint = " Job board is rate-limiting requests. Try again in a few minutes."
        return JobPageContent(
            text="",
            url=url,
            success=False,
            error=f"HTTP {status}: {e.response.reason_phrase}.{hint}"
        )
    
    except httpx.ConnectError as e:
        logger.error(f"Connection error fetching {url}: {e}")
        return JobPageContent(
            text="",
            url=url,
            success=False,
            error=f"Could not connect to server: {str(e)}"
        )
    
    except Exception as e:
        logger.error(f"Unexpected error fetching {url}: {e}")
        return JobPageContent(
            text="",
            url=url,
            success=False,
            error=f"Unexpected error: {str(e)}"
        )


def _extract_job_content(soup: BeautifulSoup) -> str:
    """Extract meaningful job posting content from BeautifulSoup object.
    
    Strategy:
    1. Look for semantic job containers
    2. Fall back to main content areas
    3. Clean up and join text
    
    Args:
        soup: BeautifulSoup parsed HTML
        
    Returns:
        Cleaned text content
    """
    # Remove noise elements
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript"]):
        tag.decompose()
    
    # Try to find job-specific containers (ordered by specificity)
    selectors = [
        # Job posting specific
        '[class*="job-description"]',
        '[class*="posting"]',
        '[class*="job-detail"]',
        '[class*="job-content"]',
        '[id*="job"]',
        '[class*="description"]',
        
        # Semantic HTML
        'article',
        '[role="main"]',
        'main',
        '.content',
        '#content',
        
        # ATS-specific patterns
        '[class*="greenhouse"]',
        '[class*="lever"]',
        '[class*="workday"]',
        '[class*="ashby"]',
    ]
    
    # Try each selector
    for selector in selectors:
        elements = soup.select(selector)
        if elements:
            # Take the first (usually largest) match
            content = elements[0]
            text = content.get_text(separator="\n", strip=True)
            if len(text.strip()) > 100:  # Must have substantial content
                logger.debug(f"Found content using selector: {selector}")
                return _clean_text(text)
    
    # Fallback: use body content
    body = soup.find("body")
    if body:
        text = body.get_text(separator="\n", strip=True)
        return _clean_text(text)
    
    # Last resort: all text
    return _clean_text(soup.get_text(separator="\n", strip=True))


def _clean_text(text: str) -> str:
    """Clean extracted text content.
    
    Args:
        text: Raw text from HTML
        
    Returns:
        Cleaned and normalized text
    """
    import re
    
    # Replace multiple whitespace with single spaces
    text = re.sub(r'\s+', ' ', text)
    
    # Replace multiple newlines with double newlines
    text = re.sub(r'\n\s*\n', '\n\n', text)
    
    # Remove leading/trailing whitespace
    text = text.strip()
    
    # Remove common boilerplate patterns (case insensitive)
    boilerplate_patterns = [
        r'(privacy policy|cookie policy|terms of use|subscribe to newsletter).*?\n',
        r'follow us on.*?\n',
        r'©.*?all rights reserved.*?\n',
        r'this website uses cookies.*?\n',
    ]
    
    for pattern in boilerplate_patterns:
        text = re.sub(pattern, '', text, flags=re.IGNORECASE | re.MULTILINE)
    
    return text.strip()