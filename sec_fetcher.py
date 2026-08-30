"""
sec_fetcher.py — Pull 10-Q filings from SEC EDGAR (no API key required).

Flow:
  1. get_cik(ticker)           → CIK string (padded to 10 digits)
  2. get_10q_filings(cik, n)   → list of filing metadata dicts
  3. download_filing(filing)   → raw HTML text of the primary document
"""

import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()

# EDGAR requires a descriptive User-Agent or requests get throttled/blocked.
_DEFAULT_UA = "Reflexive_Alpha_ReadingRoom research@example.com"
USER_AGENT = os.getenv("EDGAR_USER_AGENT", _DEFAULT_UA)

HEADERS = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip, deflate"}

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
FILING_BASE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{doc}"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get(url: str, **kwargs) -> requests.Response:
    """Rate-limited GET with EDGAR-friendly headers."""
    time.sleep(0.12)  # EDGAR asks for ≤10 req/s
    resp = requests.get(url, headers=HEADERS, timeout=30, **kwargs)
    resp.raise_for_status()
    return resp


_ticker_map: dict | None = None

def _load_ticker_map() -> dict:
    """Cache the full EDGAR ticker→CIK map in memory (fetched once per process)."""
    global _ticker_map
    if _ticker_map is None:
        data = _get(TICKERS_URL).json()
        # data: {"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."}, ...}
        _ticker_map = {v["ticker"].upper(): str(v["cik_str"]) for v in data.values()}
    return _ticker_map


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_cik(ticker: str) -> str:
    """Return the 10-digit zero-padded CIK for a ticker symbol."""
    mapping = _load_ticker_map()
    ticker = ticker.upper().strip()
    if ticker not in mapping:
        raise ValueError(f"Ticker '{ticker}' not found in EDGAR. Check the symbol.")
    return mapping[ticker].zfill(10)


def get_10q_filings(cik: str, num_quarters: int = 4) -> list[dict]:
    """
    Return metadata for the most recent `num_quarters` 10-Q filings.

    Each dict contains:
        ticker, cik, accession_number, filing_date, report_date,
        primary_document, form
    """
    url = SUBMISSIONS_URL.format(cik=cik)
    data = _get(url).json()

    filings = data.get("filings", {}).get("recent", {})
    forms = filings.get("form", [])
    accessions = filings.get("accessionNumber", [])
    filing_dates = filings.get("filingDate", [])
    report_dates = filings.get("reportDate", [])
    primary_docs = filings.get("primaryDocument", [])

    results = []
    for form, acc, fd, rd, doc in zip(forms, accessions, filing_dates, report_dates, primary_docs):
        if form != "10-Q":
            continue
        results.append({
            "cik": cik.lstrip("0"),  # bare CIK for URL construction
            "accession_number": acc,
            "filing_date": fd,
            "report_date": rd,
            "primary_document": doc,
            "form": form,
        })
        if len(results) >= num_quarters:
            break

    if not results:
        raise ValueError(f"No 10-Q filings found for CIK {cik}.")

    return results


def download_filing(filing: dict) -> str:
    """
    Download and return the raw HTML text of the primary 10-Q document.

    Args:
        filing: A dict from get_10q_filings().

    Returns:
        Raw HTML string of the filing.
    """
    acc_dashes = filing["accession_number"]           # e.g. "0000320193-24-000123"
    acc_nodash = acc_dashes.replace("-", "")          # e.g. "000032019324000123"
    cik = filing["cik"]
    doc = filing["primary_document"]

    url = FILING_BASE_URL.format(cik=cik, accession=acc_nodash, doc=doc)
    resp = _get(url)
    return resp.text


def fetch_ticker_filings(ticker: str, num_quarters: int = 4) -> list[dict]:
    """
    Convenience function: CIK lookup + filing list in one call.

    Returns list of filing dicts, each with an extra 'ticker' key.
    """
    cik = get_cik(ticker)
    filings = get_10q_filings(cik, num_quarters)
    for f in filings:
        f["ticker"] = ticker.upper()
    return filings


if __name__ == "__main__":
    import sys
    ticker = sys.argv[1] if len(sys.argv) > 1 else "AAPL"
    filings = fetch_ticker_filings(ticker, num_quarters=2)
    for f in filings:
        print(f"{f['ticker']}  {f['report_date']}  {f['filing_date']}  {f['accession_number']}")
