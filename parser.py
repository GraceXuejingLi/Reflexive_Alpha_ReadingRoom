"""
parser.py — Extract key sections from 10-Q HTML filings.

10-Q filings are HTML documents with inconsistent structure across companies,
so we use a two-pass approach:
  1. BeautifulSoup strips tags and collapses whitespace → clean plain text
  2. Regex pattern matching finds the standard Item headers and slices sections

Sections extracted:
  - mda          : Item 2 — Management's Discussion and Analysis
  - risk_factors : Item 1A — Risk Factors
  - controls     : Item 4 — Controls and Procedures (smaller, useful for governance signals)
"""

import re
import warnings
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

# SEC filings often carry an XML declaration even though the body is plain
# XHTML — we only want text extraction, so the parser-choice warning is noise.
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

# ---------------------------------------------------------------------------
# Item header patterns (case-insensitive, handles numbering variants)
# ---------------------------------------------------------------------------

# Maps section key → list of patterns that open that section
_SECTION_OPENERS: dict[str, list[str]] = {
    "risk_factors": [
        r"item\s+1a[\.\s]*risk\s+factors",
        r"item\s+1a\b",
    ],
    "mda": [
        r"item\s+2[\.\s]*management.{0,10}discussion\s+and\s+analysis",
        r"item\s+2\b",
    ],
    "market_risk": [
        r"item\s+3[\.\s]*quantitative\s+and\s+qualitative",
        r"item\s+3\b",
    ],
    "controls": [
        r"item\s+4[\.\s]*controls\s+and\s+procedures",
        r"item\s+4\b",
    ],
}

# Section enders — when we see the *next* Part/Item we stop slicing
_SECTION_CLOSERS = [
    r"item\s+[1-9][a-z]?\b",
    r"part\s+(i{1,3}|iv|v|vi)\b",
    r"signatures?\b",
    r"exhibit\s+index",
]

_CLOSER_RE = re.compile(
    r"(?:^|\n)\s*(" + "|".join(_SECTION_CLOSERS) + r")",
    re.IGNORECASE | re.MULTILINE,
)

MAX_SECTION_CHARS = 40_000  # cap per section before sending to Claude


# ---------------------------------------------------------------------------
# HTML → plain text
# ---------------------------------------------------------------------------

def _html_to_text(html: str) -> str:
    """Strip HTML tags; normalise whitespace."""
    soup = BeautifulSoup(html, "lxml")

    # Remove noise elements
    for tag in soup(["script", "style", "head", "meta", "link", "noscript"]):
        tag.decompose()

    text = soup.get_text(separator="\n")
    # Collapse blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Collapse runs of spaces/tabs
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


# ---------------------------------------------------------------------------
# Section extraction
# ---------------------------------------------------------------------------

MIN_SECTION_CHARS = 300  # below this, a match is almost certainly a table-of-contents entry


def _find_section(text: str, opener_patterns: list[str]) -> str | None:
    """
    Find a section in the plain-text document using opener patterns.
    Returns the text from the opener to the next closer, capped at MAX_SECTION_CHARS.

    10-Q filings open with a table of contents that repeats every "Item N"
    header as a short line (e.g. "Item 2. Management's Discussion... 25").
    A plain first-match search latches onto that TOC line instead of the real
    section body. We instead scan every match of the opener pattern and take
    the first one whose slice to the next closer is long enough to be real
    content, skipping short TOC-line matches along the way.
    """
    for pattern in opener_patterns:
        opener_re = re.compile(r"(?:^|\n)\s*" + pattern, re.IGNORECASE | re.MULTILINE)
        for match in opener_re.finditer(text):
            start = match.start()
            search_from = start + len(match.group())
            closer_match = _CLOSER_RE.search(text, search_from)
            end = closer_match.start() if closer_match else len(text)
            section = text[start:end].strip()
            if len(section) >= MIN_SECTION_CHARS:
                return section[:MAX_SECTION_CHARS]
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract_sections(html: str) -> dict[str, str]:
    """
    Parse a 10-Q HTML filing and extract the key narrative sections.

    Args:
        html: Raw HTML string from EDGAR.

    Returns:
        Dict with keys: 'mda', 'risk_factors', 'market_risk', 'controls'.
        Values are plain text strings (empty string if section not found).
    """
    text = _html_to_text(html)

    sections: dict[str, str] = {}
    for key, patterns in _SECTION_OPENERS.items():
        result = _find_section(text, patterns)
        sections[key] = result or ""

    return sections


def section_summary(sections: dict[str, str]) -> dict[str, int]:
    """Return character counts per section — useful for sanity-checking extraction."""
    return {k: len(v) for k, v in sections.items()}


if __name__ == "__main__":
    import sys, json
    from sec_fetcher import fetch_ticker_filings, download_filing

    ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    print(f"Fetching most recent 10-Q for {ticker}...")
    filings = fetch_ticker_filings(ticker, num_quarters=1)
    html = download_filing(filings[0])
    sections = extract_sections(html)
    counts = section_summary(sections)
    print("Section lengths:", json.dumps(counts, indent=2))
    print("\n--- MD&A preview (first 500 chars) ---")
    print(sections["mda"][:500])
