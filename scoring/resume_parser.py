"""PDF resume text extraction using pdfplumber."""

import os
from dataclasses import dataclass


@dataclass
class ParseResult:
    """Result of parsing a resume PDF."""
    text: str
    page_count: int
    success: bool
    error: str | None = None


# Maximum file size: 10 MB
MAX_FILE_SIZE = 10 * 1024 * 1024


def extract_text_from_pdf(file_path: str) -> ParseResult:
    """Extract text from a PDF resume file.

    Handles: valid PDFs, empty PDFs, corrupted PDFs, oversized PDFs.

    Args:
        file_path: Path to the PDF file.

    Returns:
        ParseResult with extracted text and metadata.
    """
    if not os.path.exists(file_path):
        return ParseResult(text="", page_count=0, success=False, error=f"File not found: {file_path}")

    # Check file size
    file_size = os.path.getsize(file_path)
    if file_size > MAX_FILE_SIZE:
        return ParseResult(
            text="", page_count=0, success=False,
            error=f"File too large: {file_size} bytes (max {MAX_FILE_SIZE})"
        )

    if file_size == 0:
        return ParseResult(text="", page_count=0, success=False, error="File is empty (0 bytes)")

    try:
        import pdfplumber

        with pdfplumber.open(file_path) as pdf:
            page_count = len(pdf.pages)
            if page_count == 0:
                return ParseResult(text="", page_count=0, success=True, error="PDF has no pages")

            texts = []
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    texts.append(page_text.strip())

            full_text = "\n\n".join(texts)
            return ParseResult(
                text=full_text,
                page_count=page_count,
                success=True,
                error=None if full_text else "PDF pages contain no extractable text",
            )

    except Exception as e:
        return ParseResult(text="", page_count=0, success=False, error=f"Failed to parse PDF: {str(e)}")


def extract_text_from_bytes(data: bytes) -> ParseResult:
    """Extract text from PDF bytes (e.g., from uploaded file).

    Args:
        data: Raw PDF bytes.

    Returns:
        ParseResult with extracted text and metadata.
    """
    if not data:
        return ParseResult(text="", page_count=0, success=False, error="Empty data provided")

    if len(data) > MAX_FILE_SIZE:
        return ParseResult(
            text="", page_count=0, success=False,
            error=f"Data too large: {len(data)} bytes (max {MAX_FILE_SIZE})"
        )

    try:
        import io
        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            page_count = len(pdf.pages)
            if page_count == 0:
                return ParseResult(text="", page_count=0, success=True, error="PDF has no pages")

            texts = []
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    texts.append(page_text.strip())

            full_text = "\n\n".join(texts)
            return ParseResult(
                text=full_text,
                page_count=page_count,
                success=True,
                error=None if full_text else "PDF pages contain no extractable text",
            )

    except Exception as e:
        return ParseResult(text="", page_count=0, success=False, error=f"Failed to parse PDF: {str(e)}")
