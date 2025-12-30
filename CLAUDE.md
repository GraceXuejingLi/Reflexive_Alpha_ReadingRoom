# CLAUDE.md - AI Assistant Guide for Reflexive_Alpha_ReadingRoom

## Project Overview

**Reflexive_Alpha_ReadingRoom** is a personal investment analysis tool designed to accelerate 10-Q analysis for identifying mispricing opportunities in 5-10 high-conviction growth stocks. The tool quantifies the gap between management narrative and current market pricing using LLM-powered analysis to identify asymmetric risk/reward setups earlier than traditional analysis methods.

### Core Objectives
- Systematically track narrative changes in quarterly filings (10-Q)
- Use LLM-powered analysis to extract and quantify management sentiment
- Compare management narratives against current market pricing
- Identify mispricing opportunities before they're widely recognized
- Focus on 5-10 high-conviction growth stocks for depth over breadth

## Repository Status

**Current State:** Initial setup phase
- Repository initialized with basic README
- No codebase yet - clean slate for implementation
- Development branch: `claude/claude-md-mjrtw1pi0ykcjwft-vhsI9`

## Planned Architecture

### Recommended Directory Structure
```
Reflexive_Alpha_ReadingRoom/
├── src/
│   ├── data/                    # Data ingestion and storage
│   │   ├── fetchers/           # 10-Q filing fetchers (SEC EDGAR API)
│   │   ├── parsers/            # Document parsing (HTML, XBRL)
│   │   └── storage/            # Data persistence layer
│   ├── analysis/               # Core analysis engine
│   │   ├── narrative/          # LLM-powered narrative extraction
│   │   ├── quantitative/       # Financial metrics analysis
│   │   └── sentiment/          # Sentiment tracking over time
│   ├── models/                 # Data models and schemas
│   ├── api/                    # API integrations
│   │   ├── sec/                # SEC EDGAR API
│   │   ├── market_data/        # Market data providers
│   │   └── llm/                # LLM provider integrations
│   └── utils/                  # Shared utilities
├── tests/                      # Test suite
│   ├── unit/
│   ├── integration/
│   └── fixtures/
├── notebooks/                  # Jupyter notebooks for analysis
├── data/                       # Local data storage (gitignored)
│   ├── raw/                    # Raw 10-Q filings
│   ├── processed/              # Processed data
│   └── cache/                  # API response cache
├── config/                     # Configuration files
├── docs/                       # Documentation
└── scripts/                    # Utility scripts
```

## Development Guidelines

### Technology Stack Recommendations

**Backend/Core Engine:**
- **Python 3.11+** - Primary language for data analysis and LLM integration
- **pandas** - Data manipulation and analysis
- **SQLAlchemy** - Database ORM for data persistence
- **PostgreSQL** or **SQLite** - Structured data storage
- **httpx** or **requests** - HTTP client for API calls

**LLM Integration:**
- **Anthropic Claude API** - Primary LLM for narrative analysis
- **OpenAI API** - Optional secondary provider
- **LangChain** or **LlamaIndex** - Optional LLM orchestration framework

**Data Fetching:**
- **sec-edgar-downloader** or **sec-api** - SEC filing access
- **BeautifulSoup4** or **lxml** - HTML parsing
- **python-edgar** - XBRL parsing

**Testing & Quality:**
- **pytest** - Testing framework
- **pytest-cov** - Code coverage
- **black** - Code formatting
- **ruff** - Linting
- **mypy** - Type checking

### Code Conventions

#### Python Style Guide
- Follow PEP 8 style guide
- Use **black** with default settings (88 character line length)
- Use **ruff** for linting
- Use type hints for all function signatures
- Docstrings in Google style format

Example:
```python
def analyze_narrative(
    filing_text: str,
    previous_filing: str | None = None,
    model: str = "claude-3-5-sonnet-20241022"
) -> NarrativeAnalysis:
    """Analyze management narrative changes between filings.

    Args:
        filing_text: Current 10-Q filing text
        previous_filing: Previous quarter's filing for comparison
        model: LLM model identifier to use

    Returns:
        NarrativeAnalysis object with sentiment scores and key changes

    Raises:
        ValueError: If filing_text is empty
        APIError: If LLM API call fails
    """
    pass
```

#### File Organization
- One class per file for major components
- Group related functions in modules
- Keep files under 500 lines (refactor if larger)
- Use clear, descriptive names: `narrative_analyzer.py` not `na.py`

#### Naming Conventions
- **Classes:** PascalCase (`NarrativeAnalyzer`, `FilingFetcher`)
- **Functions/methods:** snake_case (`fetch_filing`, `calculate_sentiment`)
- **Constants:** UPPER_SNAKE_CASE (`MAX_RETRIES`, `API_BASE_URL`)
- **Private methods:** Leading underscore (`_parse_html`, `_cache_result`)

### Security & Secrets Management

**CRITICAL:** This tool handles financial data and API credentials.

- **Never commit API keys** - Use environment variables
- Use `.env` files with **python-dotenv** (add to .gitignore)
- Store secrets in: `~/.env` or use secret management service
- Required API keys:
  - `ANTHROPIC_API_KEY` - Claude API
  - `SEC_API_KEY` - If using paid SEC API service
  - `ALPHA_VANTAGE_API_KEY` - For market data (if used)

Example `.env`:
```bash
ANTHROPIC_API_KEY=sk-ant-...
SEC_USER_AGENT=your.email@example.com
DATABASE_URL=postgresql://localhost/reflexive_alpha
```

### Git Workflow

#### Branch Strategy
- **Main branch:** Production-ready code
- **Feature branches:** Named `claude/feature-description-sessionid`
- Current working branch: `claude/claude-md-mjrtw1pi0ykcjwft-vhsI9`

#### Commit Guidelines
- Use clear, descriptive commit messages
- Follow conventional commits format:
  ```
  feat: add 10-Q filing fetcher with SEC EDGAR API
  fix: handle rate limiting in API requests
  docs: update installation instructions
  test: add unit tests for narrative analyzer
  refactor: extract sentiment scoring to separate module
  ```

#### Before Committing
1. Run tests: `pytest`
2. Check types: `mypy src/`
3. Format code: `black src/ tests/`
4. Lint: `ruff check src/ tests/`

### Testing Strategy

#### Test Coverage Goals
- Minimum 80% code coverage
- 100% coverage for critical paths (data fetching, LLM integration)
- All edge cases for financial calculations

#### Test Organization
```python
# tests/unit/test_narrative_analyzer.py
import pytest
from src.analysis.narrative import NarrativeAnalyzer

class TestNarrativeAnalyzer:
    @pytest.fixture
    def analyzer(self):
        return NarrativeAnalyzer(model="claude-3-5-sonnet-20241022")

    def test_basic_sentiment_extraction(self, analyzer):
        """Test sentiment extraction from simple text."""
        text = "Revenue grew 50% year-over-year..."
        result = analyzer.extract_sentiment(text)
        assert result.sentiment > 0

    def test_handles_empty_input(self, analyzer):
        """Test error handling for empty input."""
        with pytest.raises(ValueError):
            analyzer.extract_sentiment("")
```

#### Test Data
- Store test fixtures in `tests/fixtures/`
- Use sample 10-Q excerpts (publicly available data only)
- Mock LLM API calls to avoid costs in tests
- Use `pytest-vcr` to record/replay API interactions

### LLM Integration Best Practices

#### Prompt Engineering
- Store prompts in separate files or constants
- Version prompts (track changes over time)
- Include examples in prompts for better results
- Use structured output formats (JSON) for parsing

Example prompt structure:
```python
NARRATIVE_ANALYSIS_PROMPT = """
Analyze the following 10-Q management discussion section and extract:

1. Key themes and topics discussed
2. Sentiment indicators (positive/negative/neutral)
3. Forward-looking statements and guidance
4. Changes from previous quarter (if provided)

Output format:
{
  "themes": ["theme1", "theme2"],
  "sentiment": {"overall": 0.7, "revenue": 0.8, "expenses": -0.2},
  "forward_looking": ["statement1", "statement2"],
  "key_changes": ["change1", "change2"]
}

Filing text:
{filing_text}

Previous quarter (for comparison):
{previous_filing}
"""
```

#### Rate Limiting & Costs
- Implement exponential backoff for API calls
- Cache LLM responses to avoid duplicate analysis
- Use batch processing where possible
- Monitor API usage and costs
- Consider using cheaper models for preliminary analysis

#### Error Handling
```python
from anthropic import Anthropic, APIError, RateLimitError
import time

def analyze_with_retry(text: str, max_retries: int = 3) -> dict:
    """Analyze text with automatic retry on failures."""
    for attempt in range(max_retries):
        try:
            client = Anthropic()
            response = client.messages.create(
                model="claude-3-5-sonnet-20241022",
                max_tokens=2048,
                messages=[{"role": "user", "content": text}]
            )
            return parse_response(response)
        except RateLimitError:
            wait_time = 2 ** attempt
            time.sleep(wait_time)
        except APIError as e:
            if attempt == max_retries - 1:
                raise
            time.sleep(1)
    raise Exception("Max retries exceeded")
```

### Data Management

#### SEC EDGAR API Usage
- **User-Agent required:** Must include your email in User-Agent header
- **Rate limits:** 10 requests per second maximum
- **Data retention:** Cache filings locally to minimize API calls
- **File formats:** 10-Q filings available in HTML, XML (XBRL), plain text

Example fetcher:
```python
import httpx
from datetime import datetime

class SECFilingFetcher:
    BASE_URL = "https://www.sec.gov/cgi-bin/browse-edgar"

    def __init__(self, user_agent: str):
        self.headers = {"User-Agent": user_agent}
        self.client = httpx.Client(headers=self.headers)

    def fetch_10q(self, ticker: str, filing_date: datetime) -> str:
        """Fetch 10-Q filing for given ticker and date."""
        # Implementation here
        pass
```

#### Data Storage Strategy
- **Raw filings:** Store as-is for reprocessing
- **Processed data:** Store in structured format (database)
- **Analysis results:** Cache to avoid re-analysis
- **Version tracking:** Track which analysis version produced results

### Configuration Management

Use a hierarchical configuration system:

```python
# config/default.py
DEFAULT_CONFIG = {
    "llm": {
        "provider": "anthropic",
        "model": "claude-3-5-sonnet-20241022",
        "max_tokens": 2048,
        "temperature": 0.1
    },
    "sec": {
        "rate_limit": 9,  # Under 10/sec limit
        "cache_days": 365
    },
    "analysis": {
        "min_text_length": 100,
        "sentiment_threshold": 0.3
    }
}
```

Load config with overrides from environment:
```python
import os
from typing import Any

def get_config(key: str, default: Any = None) -> Any:
    """Get config value with environment override."""
    env_key = key.upper().replace(".", "_")
    return os.getenv(env_key, DEFAULT_CONFIG.get(key, default))
```

### Performance Considerations

#### Optimization Priorities
1. **Cache aggressively:** LLM calls are expensive (time + money)
2. **Batch processing:** Analyze multiple filings in parallel
3. **Lazy loading:** Don't load all data into memory
4. **Database indexing:** Index ticker, filing_date, analysis_date
5. **Async operations:** Use asyncio for I/O-bound operations

Example async implementation:
```python
import asyncio
import httpx

async def fetch_multiple_filings(tickers: list[str]) -> list[str]:
    """Fetch filings for multiple tickers concurrently."""
    async with httpx.AsyncClient() as client:
        tasks = [fetch_filing_async(client, ticker) for ticker in tickers]
        return await asyncio.gather(*tasks)
```

### Documentation Requirements

#### Code Documentation
- All public functions/classes must have docstrings
- Include type hints for all parameters and returns
- Document side effects and state changes
- Link to external resources (SEC documentation, API docs)

#### Project Documentation
Create these docs as the project grows:
- `docs/SETUP.md` - Installation and setup guide
- `docs/API.md` - API documentation for key modules
- `docs/ANALYSIS.md` - Explanation of analysis methodology
- `docs/DATA_SOURCES.md` - Data sources and formats
- `docs/EXAMPLES.md` - Usage examples and tutorials

### Dependency Management

Use **Poetry** or **pip-tools** for dependency management:

**pyproject.toml** (Poetry):
```toml
[tool.poetry]
name = "reflexive-alpha-readingroom"
version = "0.1.0"
description = "10-Q analysis tool for identifying mispricing opportunities"
authors = ["Your Name <your.email@example.com>"]

[tool.poetry.dependencies]
python = "^3.11"
anthropic = "^0.18.0"
pandas = "^2.2.0"
sqlalchemy = "^2.0.0"
httpx = "^0.27.0"
python-dotenv = "^1.0.0"
pydantic = "^2.6.0"

[tool.poetry.group.dev.dependencies]
pytest = "^8.0.0"
pytest-cov = "^4.1.0"
black = "^24.0.0"
ruff = "^0.2.0"
mypy = "^1.8.0"
```

### Key Technical Decisions

#### Why Python?
- Dominant language for data analysis and ML
- Rich ecosystem for financial data (pandas, numpy)
- Excellent LLM integration libraries
- Fast prototyping for iterative development

#### Why Claude API?
- Superior long-context understanding for 10-Q analysis
- Strong reasoning for nuanced financial narrative analysis
- Better at following structured output formats
- Cost-effective for this use case

#### Data Storage: PostgreSQL vs SQLite
- **Start with SQLite** - Simple, no setup, sufficient for 5-10 stocks
- **Migrate to PostgreSQL** - When scaling beyond 20 stocks or need concurrent access
- Use SQLAlchemy ORM - Makes migration seamless

### Common Pitfalls to Avoid

1. **Over-engineering early:** Start simple, add complexity as needed
2. **Ignoring rate limits:** SEC EDGAR will block if you exceed 10 req/sec
3. **Not caching LLM responses:** Expensive to re-analyze same content
4. **Parsing fragility:** 10-Q formats vary, build robust parsers
5. **Ignoring market hours:** Some APIs have delayed data
6. **Hardcoding stock lists:** Make the stock list configurable
7. **Missing error handling:** Network issues, API errors are common
8. **Not validating financial data:** Always sanity check extracted numbers

### Development Workflow for AI Assistants

When working on this project:

1. **Understand the context:** This is a financial analysis tool - accuracy is critical
2. **Start small:** Build one component at a time, test thoroughly
3. **Prioritize data quality:** Garbage in, garbage out
4. **Document decisions:** Financial logic should be well-documented
5. **Test with real data:** Use actual 10-Q filings from SEC EDGAR
6. **Consider edge cases:** Different companies have different filing formats
7. **Monitor costs:** LLM API calls add up quickly
8. **Version analysis logic:** Track when analysis methods change

### Quick Start Commands (When Implemented)

```bash
# Setup (future)
poetry install
cp .env.example .env  # Edit with your API keys

# Run analysis (future)
python -m src.main --ticker AAPL --quarters 4

# Run tests (future)
pytest --cov=src tests/

# Format and lint (future)
black src/ tests/
ruff check src/ tests/
mypy src/
```

### Resources & References

#### SEC EDGAR
- [EDGAR API Documentation](https://www.sec.gov/developer)
- [10-Q Filing Search](https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&type=10-Q)
- [EDGAR User Guide](https://www.sec.gov/oiea/Article/edgarguide.html)

#### LLM Integration
- [Anthropic Claude API Docs](https://docs.anthropic.com/)
- [Prompt Engineering Guide](https://docs.anthropic.com/claude/docs/prompt-engineering)

#### Financial Data
- [XBRL.org](https://www.xbrl.org/) - Financial data standard
- [SEC Filing Manual](https://www.sec.gov/info/edgar/forms/edgform.pdf)

### Contact & Support

This is a personal project. For questions or contributions:
- Open an issue on GitHub
- Refer to README.md for project overview
- Check documentation in `docs/` folder (when available)

---

**Last Updated:** 2025-12-30
**Repository State:** Initial setup, no codebase yet
**Current Branch:** `claude/claude-md-mjrtw1pi0ykcjwft-vhsI9`
