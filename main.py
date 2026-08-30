"""
main.py — CLI for the Reflexive Alpha Reading Room.

Commands:
    python main.py analyze AAPL               # analyse last 2 quarters + drift
    python main.py analyze AAPL --quarters 4  # analyse last N quarters
    python main.py drift AAPL                 # show saved drift report
    python main.py list AAPL                  # list saved analyses
    python main.py watchlist AAPL MSFT GOOGL  # run full pipeline on multiple tickers

Workflow per ticker per quarter:
    1. Fetch 10-Q filing list from EDGAR
    2. Download primary document (HTML)
    3. Extract MD&A + Risk Factors sections
    4. Send to Claude for narrative analysis (with prompt caching)
    5. Compare consecutive quarters → drift report
    6. Print results + save to data/

Already-analysed quarters are loaded from disk (no redundant API calls).
"""

import argparse
import sys

from sec_fetcher import fetch_ticker_filings, download_filing
from parser import extract_sections
from analyzer import analyze_quarter, analyze_drift, print_analysis, print_drift
from storage import (
    save_analysis, load_analysis, analysis_exists,
    save_drift, load_drift, drift_exists,
    list_quarters, load_all_analyses, make_quarter_label,
)


# ---------------------------------------------------------------------------
# Core pipeline
# ---------------------------------------------------------------------------

def run_ticker(ticker: str, num_quarters: int = 2, force: bool = False) -> None:
    """Full pipeline for a single ticker."""
    print(f"\n{'─'*60}")
    print(f"  Analysing {ticker.upper()} — fetching {num_quarters} quarters from EDGAR")
    print(f"{'─'*60}")

    # Step 1: Get filing metadata
    filings = fetch_ticker_filings(ticker, num_quarters=num_quarters)
    print(f"  Found {len(filings)} 10-Q filings")

    analyses = []

    for filing in filings:
        quarter = make_quarter_label(filing["report_date"])

        # Check if we already have this quarter on disk
        if not force and analysis_exists(ticker, quarter):
            print(f"  [{quarter}] Loading cached analysis...")
            analysis = load_analysis(ticker, quarter)
        else:
            print(f"  [{quarter}] Downloading filing ({filing['filing_date']})...")
            html = download_filing(filing)

            print(f"  [{quarter}] Extracting sections...")
            sections = extract_sections(html)

            mda_len = len(sections.get("mda", ""))
            rf_len = len(sections.get("risk_factors", ""))
            print(f"  [{quarter}] MD&A: {mda_len:,} chars | Risk Factors: {rf_len:,} chars")

            if mda_len < 200:
                print(f"  [{quarter}] WARNING: MD&A section is very short — parser may have missed it.")

            print(f"  [{quarter}] Sending to Claude for analysis...")
            analysis = analyze_quarter(
                ticker=ticker,
                filing_date=filing["filing_date"],
                report_date=filing["report_date"],
                quarter=quarter,
                sections=sections,
            )
            path = save_analysis(analysis)
            print(f"  [{quarter}] Saved → {path}")

        analyses.append(analysis)
        print_analysis(analysis)

    # Step 2: Drift comparison (most recent vs one prior)
    if len(analyses) >= 2:
        current = analyses[0]
        prior = analyses[1]

        if not force and drift_exists(ticker, current.quarter, prior.quarter):
            print(f"\n  Loading cached drift report...")
            drift = load_drift(ticker, current.quarter, prior.quarter)
        else:
            print(f"\n  Computing narrative drift {prior.quarter} → {current.quarter}...")
            drift = analyze_drift(ticker, current, prior)
            path = save_drift(drift)
            print(f"  Drift saved → {path}")

        print_drift(drift)


# ---------------------------------------------------------------------------
# CLI commands
# ---------------------------------------------------------------------------

def cmd_analyze(args) -> None:
    ticker = args.ticker.upper()
    run_ticker(ticker, num_quarters=args.quarters, force=args.force)


def cmd_drift(args) -> None:
    ticker = args.ticker.upper()
    quarters = list_quarters(ticker)
    if len(quarters) < 2:
        print(f"Need at least 2 saved quarters for {ticker}. Run: python main.py analyze {ticker}")
        sys.exit(1)

    current_q, prior_q = quarters[0], quarters[1]

    if drift_exists(ticker, current_q, prior_q):
        drift = load_drift(ticker, current_q, prior_q)
        print_drift(drift)
    else:
        current = load_analysis(ticker, current_q)
        prior = load_analysis(ticker, prior_q)
        drift = analyze_drift(ticker, current, prior)
        save_drift(drift)
        print_drift(drift)


def cmd_list(args) -> None:
    ticker = args.ticker.upper()
    quarters = list_quarters(ticker)
    if not quarters:
        print(f"No saved analyses for {ticker}.")
        return
    print(f"\nSaved analyses for {ticker}:")
    for q in quarters:
        a = load_analysis(ticker, q)
        if a:
            print(f"  {q}  |  {a.overall_sentiment:10s}  |  confidence {a.confidence_score}/10  |  filed {a.filing_date}")


def cmd_watchlist(args) -> None:
    tickers = [t.upper() for t in args.tickers]
    for ticker in tickers:
        try:
            run_ticker(ticker, num_quarters=args.quarters, force=args.force)
        except Exception as e:
            print(f"\n  ERROR processing {ticker}: {e}")

    # Summary table
    print(f"\n{'='*70}")
    print(f"  WATCHLIST SUMMARY")
    print(f"{'='*70}")
    print(f"  {'TICKER':<8}  {'QUARTER':<10}  {'SENTIMENT':<12}  {'CONF':>4}  INSIGHT")
    print(f"  {'─'*64}")
    for ticker in tickers:
        quarters = list_quarters(ticker)
        if not quarters:
            continue
        a = load_analysis(ticker, quarters[0])
        if a:
            insight = a.market_gap_hypothesis[:55] + "..." if len(a.market_gap_hypothesis) > 55 else a.market_gap_hypothesis
            print(f"  {ticker:<8}  {a.quarter:<10}  {a.overall_sentiment:<12}  {a.confidence_score:>4}  {insight}")


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Reflexive Alpha Reading Room — 10-Q narrative analysis",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py analyze AAPL
  python main.py analyze AAPL --quarters 4 --force
  python main.py drift MSFT
  python main.py list GOOGL
  python main.py watchlist AAPL MSFT GOOGL META NVDA
        """,
    )
    sub = p.add_subparsers(dest="command", required=True)

    # analyze
    p_analyze = sub.add_parser("analyze", help="Run full analysis for a ticker")
    p_analyze.add_argument("ticker", help="Stock ticker symbol, e.g. AAPL")
    p_analyze.add_argument("--quarters", type=int, default=2, help="Number of quarters to fetch (default: 2)")
    p_analyze.add_argument("--force", action="store_true", help="Re-analyse even if cached results exist")
    p_analyze.set_defaults(func=cmd_analyze)

    # drift
    p_drift = sub.add_parser("drift", help="Show the drift report for the two most recent quarters")
    p_drift.add_argument("ticker", help="Stock ticker symbol")
    p_drift.set_defaults(func=cmd_drift)

    # list
    p_list = sub.add_parser("list", help="List all saved analyses for a ticker")
    p_list.add_argument("ticker", help="Stock ticker symbol")
    p_list.set_defaults(func=cmd_list)

    # watchlist
    p_watch = sub.add_parser("watchlist", help="Run analysis on multiple tickers")
    p_watch.add_argument("tickers", nargs="+", help="Stock ticker symbols")
    p_watch.add_argument("--quarters", type=int, default=2, help="Quarters per ticker (default: 2)")
    p_watch.add_argument("--force", action="store_true", help="Re-analyse even if cached")
    p_watch.set_defaults(func=cmd_watchlist)

    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
