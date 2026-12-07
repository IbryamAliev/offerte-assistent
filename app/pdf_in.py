"""Text out of an uploaded PDF."""
from __future__ import annotations

import io

from pypdf import PdfReader

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES = 10
MAX_CHARS = 20000


class PdfError(Exception):
    """code: 'too_big', 'too_long', 'unreadable' or 'no_text'."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def pdf_text(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise PdfError("too_big")
    try:
        pages = PdfReader(io.BytesIO(data)).pages
        if len(pages) > MAX_PAGES:
            raise PdfError("too_long")
        text = "\n".join(page.extract_text() for page in pages).strip()
    except PdfError:
        raise
    except Exception:  # pypdf raises many kinds of errors on broken files
        raise PdfError("unreadable")
    if not text:
        raise PdfError("no_text")  # a scan: this demo does not read images
    if len(text) > MAX_CHARS:
        raise PdfError("too_long")
    return text
