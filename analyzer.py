
"""
analyzer.py — Claude-powered 10-Q narrative analysis.

Two main functions:
  analyze_quarter(ticker, quarter_label, sections)
      → NarrativeAnalysis for a single filing

  analyze_drift(ticker, current_analysis, prior_analysis)
      → DriftReport quantifying how the narrative shifted quarter-over-quarter

Cost strategy:
  - Prompt caching on the large filing text (saves ~90% on repeated analysis)
  - Streaming to avoid HTTP timeouts on long outputs
  - Adaptive thinking for nuanced multi-factor judgement
"""

import json
import os
from dataclasses import dataclass, field, asdict

import anthropic
from dotenv import load_dotenv

load_dotenv()

client = anthropic.Anthropic()
MODEL = "claude-opus-4-6"

# ---------------------------------------------------------------------------
# Output schemas (plain dataclasses — no heavy ORM dependency)
# ---------------------------------------------------------------------------

@dataclass
class NarrativeAnalysis:
    ticker: str
    quarter: str          # e.g. "2024-Q3"
    filing_date: str
    report_date: str

    # Tone
    overall_sentiment: str       # "optimistic" | "cautious" | "neutral" | "concerned"
    confidence_score: int        # 1-10 (how confident mgmt sounds)
    tone_descriptor: str         # one-line characterisation, e.g. "measured optimism with macro hedging"

    # Narrative themes
    top_themes: list[str]        # top 5 themes management emphasised
    revenue_narrative: str       # what mgmt said about revenue trajectory
    margin_narrative: str        # what mgmt said about margins / cost structure
    growth_drivers: list[str]    # cited growth catalysts
    key_risks: list[str]         # cited risks or headwinds

    # Forward signal
    forward_guidance: str        # explicit or implicit guidance language
    management_confidence_signals: list[str]   # phrases that reveal conviction level

    # Potential mispricing flag
    market_gap_hypothesis: str   # "what the market may be missing based on this narrative"

    # Raw token usage for cost tracking
    input_tokens: int = 0
    cache_read_tokens: int = 0
    output_tokens: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class DriftReport:
    ticker: str
    current_quarter: str
    prior_quarter: str

    # Overall drift
    drift_magnitude: str         # "significant" | "moderate" | "minor" | "none"
    drift_direction: str         # "more optimistic" | "more cautious" | "mixed" | "stable"
    drift_summary: str           # 2-3 sentence plain-English summary of what changed

    # Specifics
    new_risks: list[str]         # risks not mentioned in prior quarter
    dropped_risks: list[str]     # risks mgmt stopped mentioning
    strengthened_themes: list[str]  # themes given more emphasis
    weakened_themes: list[str]      # themes given less emphasis

    # Signal
    tone_change: str             # describe the tonal shift
    forward_signal: str          # what this drift implies for the stock

    # Mispricing opportunity
    asymmetric_setup: str        # "bullish" | "bearish" | "neutral"
    conviction_note: str         # the key insight — why this drift matters

    input_tokens: int = 0
    cache_read_tokens: int = 0
    output_tokens: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """You are a senior fundamental investment analyst specialising in identifying \
narrative shifts in SEC 10-Q filings that precede stock re-ratings.

Your analytical edge is quantifying the gap between management's stated narrative and what the \
market currently prices in. You read between the lines: word choice, emphasis, what's omitted, \
hedge language, and changes in the order of risk disclosures all matter.

You always respond with valid JSON matching the exact schema requested. No markdown fences, no \
extra keys, no commentary outside the JSON object."""


_ANALYSIS_PROMPT_TEMPLATE = """Analyse the following 10-Q filing sections for {ticker} (fiscal period ending {report_date}, filed {filing_date}).

<mda>
{mda}
</mda>

<risk_factors>
{risk_factors}
</risk_factors>

<forward_guidance_signals>
{market_risk}
</forward_guidance_signals>

Return a JSON object with exactly these keys:
{{
  "overall_sentiment": "<optimistic|cautious|neutral|concerned>",
  "confidence_score": <integer 1-10>,
  "tone_descriptor": "<one-line characterisation>",
  "top_themes": ["<theme1>", "<theme2>", "<theme3>", "<theme4>", "<theme5>"],
  "revenue_narrative": "<what management said about revenue trajectory>",
  "margin_narrative": "<what management said about margins and cost structure>",
  "growth_drivers": ["<driver1>", "<driver2>", "<driver3>"],
  "key_risks": ["<risk1>", "<risk2>", "<risk3>", "<risk4>"],
  "forward_guidance": "<explicit or implicit guidance language>",
  "management_confidence_signals": ["<phrase or signal>", "<phrase or signal>"],
  "market_gap_hypothesis": "<what the market may be missing based on this narrative>"
}}"""


_DRIFT_PROMPT_TEMPLATE = """You are comparing two consecutive 10-Q narrative analyses for {ticker}.

CURRENT QUARTER ({current_quarter}):
{current_json}

PRIOR QUARTER ({prior_quarter}):
{prior_json}

Identify the narrative drift between these two quarters and return a JSON object with exactly these keys:
{{
  "drift_magnitude": "<significant|moderate|minor|none>",
  "drift_direction": "<more optimistic|more cautious|mixed|stable>",
  "drift_summary": "<2-3 sentence plain-English summary of what changed in management's narrative>",
  "new_risks": ["<risk added in current quarter>"],
  "dropped_risks": ["<risk dropped vs prior quarter>"],
  "strengthened_themes": ["<theme given more emphasis>"],
  "weakened_themes": ["<theme given less emphasis>"],
  "tone_change": "<describe the tonal shift>",
  "forward_signal": "<what this drift implies for the next 1-2 quarters>",
  "asymmetric_setup": "<bullish|bearish|neutral>",
  "conviction_note": "<the single key insight — why this drift matters for the stock>"
}}"""


# ---------------------------------------------------------------------------
# Core analysis
# ---------------------------------------------------------------------------

def analyze_quarter(
    ticker: str,
    filing_date: str,
    report_date: str,
    quarter: str,
    sections: dict[str, str],
) -> NarrativeAnalysis:
    """
    Run Claude analysis on a single 10-Q's extracted sections.

    Uses prompt caching on the filing text (cache_control on the user message)
    so that repeated calls to the same filing are ~10x cheaper.
    """
    filing_text_block = _ANALYSIS_PROMPT_TEMPLATE.format(
        ticker=ticker,
        report_date=report_date,
        filing_date=filing_date,
        mda=sections.get("mda", "Not found."),
        risk_factors=sections.get("risk_factors", "Not found."),
        market_risk=sections.get("market_risk", "Not found."),
    )

    with client.messages.stream(
        model=MODEL,
        max_tokens=4096,
        thinking={"type": "adaptive"},
        system=_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": filing_text_block,
                        # Cache the filing text — repeated calls to the same filing
                        # (e.g. re-running analysis) serve from cache at 10% cost
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
            }
        ],
    ) as stream:
        final = stream.get_final_message()

    raw_text = next(b.text for b in final.content if b.type == "text")
    data = json.loads(raw_text)

    usage = final.usage
    return NarrativeAnalysis(
        ticker=ticker,
        quarter=quarter,
        filing_date=filing_date,
        report_date=report_date,
        overall_sentiment=data["overall_sentiment"],
        confidence_score=data["confidence_score"],
        tone_descriptor=data["tone_descriptor"],
        top_themes=data["top_themes"],
        revenue_narrative=data["revenue_narrative"],
        margin_narrative=data["margin_narrative"],
        growth_drivers=data["growth_drivers"],
        key_risks=data["key_risks"],
        forward_guidance=data["forward_guidance"],
        management_confidence_signals=data["management_confidence_signals"],
        market_gap_hypothesis=data["market_gap_hypothesis"],
        input_tokens=usage.input_tokens,
        cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0),
        output_tokens=usage.output_tokens,
    )


def analyze_drift(
    ticker: str,
    current: NarrativeAnalysis,
    prior: NarrativeAnalysis,
) -> DriftReport:
    """
    Compare two NarrativeAnalysis objects and produce a DriftReport.

    The drift analysis itself is light-weight (no long document in context),
    so it runs fast and cheap.
    """
    prompt = _DRIFT_PROMPT_TEMPLATE.format(
        ticker=ticker,
        current_quarter=current.quarter,
        current_json=json.dumps(current.to_dict(), indent=2),
        prior_quarter=prior.quarter,
        prior_json=json.dumps(prior.to_dict(), indent=2),
    )

    with client.messages.stream(
        model=MODEL,
        max_tokens=2048,
        thinking={"type": "adaptive"},
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        final = stream.get_final_message()

    raw_text = next(b.text for b in final.content if b.type == "text")
    data = json.loads(raw_text)

    usage = final.usage
    return DriftReport(
        ticker=ticker,
        current_quarter=current.quarter,
        prior_quarter=prior.quarter,
        drift_magnitude=data["drift_magnitude"],
        drift_direction=data["drift_direction"],
        drift_summary=data["drift_summary"],
        new_risks=data["new_risks"],
        dropped_risks=data["dropped_risks"],
        strengthened_themes=data["strengthened_themes"],
        weakened_themes=data["weakened_themes"],
        tone_change=data["tone_change"],
        forward_signal=data["forward_signal"],
        asymmetric_setup=data["asymmetric_setup"],
        conviction_note=data["conviction_note"],
        input_tokens=usage.input_tokens,
        cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0),
        output_tokens=usage.output_tokens,
    )


def print_analysis(analysis: NarrativeAnalysis) -> None:
    """Pretty-print a NarrativeAnalysis to stdout."""
    print(f"\n{'='*60}")
    print(f"  {analysis.ticker}  |  {analysis.quarter}  |  Filed: {analysis.filing_date}")
    print(f"{'='*60}")
    print(f"  Sentiment  : {analysis.overall_sentiment.upper()}  (confidence {analysis.confidence_score}/10)")
    print(f"  Tone       : {analysis.tone_descriptor}")
    print(f"\n  Top Themes:")
    for t in analysis.top_themes:
        print(f"    • {t}")
    print(f"\n  Revenue    : {analysis.revenue_narrative}")
    print(f"  Margins    : {analysis.margin_narrative}")
    print(f"\n  Growth Drivers:")
    for d in analysis.growth_drivers:
        print(f"    + {d}")
    print(f"\n  Key Risks:")
    for r in analysis.key_risks:
        print(f"    ! {r}")
    print(f"\n  Forward Guidance:")
    print(f"    {analysis.forward_guidance}")
    print(f"\n  Market Gap Hypothesis:")
    print(f"    >> {analysis.market_gap_hypothesis}")
    print(f"\n  Tokens: {analysis.input_tokens} in / {analysis.cache_read_tokens} cached / {analysis.output_tokens} out")


def print_drift(drift: DriftReport) -> None:
    """Pretty-print a DriftReport to stdout."""
    print(f"\n{'='*60}")
    print(f"  DRIFT: {drift.ticker}  |  {drift.prior_quarter} → {drift.current_quarter}")
    print(f"{'='*60}")
    print(f"  Magnitude  : {drift.drift_magnitude.upper()}")
    print(f"  Direction  : {drift.drift_direction}")
    print(f"\n  Summary:")
    print(f"    {drift.drift_summary}")
    if drift.new_risks:
        print(f"\n  New Risks Flagged:")
        for r in drift.new_risks:
            print(f"    ++ {r}")
    if drift.dropped_risks:
        print(f"\n  Risks Dropped:")
        for r in drift.dropped_risks:
            print(f"    -- {r}")
    print(f"\n  Tone Change:")
    print(f"    {drift.tone_change}")
    print(f"\n  Forward Signal:")
    print(f"    {drift.forward_signal}")
    print(f"\n  Setup    : {drift.asymmetric_setup.upper()}")
    print(f"  Key Insight:")
    print(f"    >> {drift.conviction_note}")
