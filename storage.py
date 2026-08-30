"""
storage.py — Persist NarrativeAnalysis and DriftReport objects as JSON.

Directory layout:
    data/
        AAPL/
            2024-Q3_analysis.json
            2024-Q2_analysis.json
            2024-Q3_vs_2024-Q2_drift.json
        MSFT/
            ...

This keeps every quarter's analysis on disk so you can:
  - Re-run drift comparisons without re-calling Claude
  - Track narrative evolution over time
  - Avoid re-analysing filings you've already processed
"""

import json
import os
from pathlib import Path
from dataclasses import asdict

from analyzer import NarrativeAnalysis, DriftReport

DATA_DIR = Path(__file__).parent / "data"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _ticker_dir(ticker: str) -> Path:
    d = DATA_DIR / ticker.upper()
    d.mkdir(parents=True, exist_ok=True)
    return d


def _analysis_path(ticker: str, quarter: str) -> Path:
    return _ticker_dir(ticker) / f"{quarter}_analysis.json"


def _drift_path(ticker: str, current_q: str, prior_q: str) -> Path:
    return _ticker_dir(ticker) / f"{current_q}_vs_{prior_q}_drift.json"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def save_analysis(analysis: NarrativeAnalysis) -> Path:
    """Write a NarrativeAnalysis to disk. Returns the file path."""
    path = _analysis_path(analysis.ticker, analysis.quarter)
    path.write_text(json.dumps(asdict(analysis), indent=2))
    return path


def load_analysis(ticker: str, quarter: str) -> NarrativeAnalysis | None:
    """Load a saved NarrativeAnalysis, or return None if not found."""
    path = _analysis_path(ticker, quarter)
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    return NarrativeAnalysis(**data)


def analysis_exists(ticker: str, quarter: str) -> bool:
    return _analysis_path(ticker, quarter).exists()


def list_quarters(ticker: str) -> list[str]:
    """Return stored quarter labels for a ticker, sorted newest-first."""
    d = _ticker_dir(ticker)
    quarters = []
    for f in d.glob("*_analysis.json"):
        quarters.append(f.stem.replace("_analysis", ""))
    return sorted(quarters, reverse=True)


def save_drift(drift: DriftReport) -> Path:
    """Write a DriftReport to disk. Returns the file path."""
    path = _drift_path(drift.ticker, drift.current_quarter, drift.prior_quarter)
    path.write_text(json.dumps(asdict(drift), indent=2))
    return path


def load_drift(ticker: str, current_q: str, prior_q: str) -> DriftReport | None:
    """Load a saved DriftReport, or return None if not found."""
    path = _drift_path(ticker, current_q, prior_q)
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    return DriftReport(**data)


def drift_exists(ticker: str, current_q: str, prior_q: str) -> bool:
    return _drift_path(ticker, current_q, prior_q).exists()


def load_all_analyses(ticker: str) -> list[NarrativeAnalysis]:
    """Return all saved analyses for a ticker, sorted newest-first."""
    quarters = list_quarters(ticker)
    results = []
    for q in quarters:
        a = load_analysis(ticker, q)
        if a:
            results.append(a)
    return results


def make_quarter_label(report_date: str) -> str:
    """
    Convert a EDGAR report date (YYYY-MM-DD) to a compact quarter label.
    e.g. "2024-09-30" → "2024-Q3"
    """
    year, month, _ = report_date.split("-")
    month = int(month)
    if month <= 3:
        q = "Q1"
    elif month <= 6:
        q = "Q2"
    elif month <= 9:
        q = "Q3"
    else:
        q = "Q4"
    return f"{year}-{q}"
