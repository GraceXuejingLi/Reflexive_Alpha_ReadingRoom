# Reflexive Alpha Reading Room

An agentic RAG system over SEC 10-Q filings: ask natural-language questions about
a company's quarterly filings (lookup, calculation, or multi-hop) and get
grounded, cited answers — evaluated against a hand-built golden set, not just
demoed on cherry-picked queries.

**Companies in the working set:** NVDA, MRVL, AAOI, MU — chosen to cover
different points in the AI-infra stack (GPU compute, custom silicon, optical
interconnect, memory) and different filing shapes (huge/small sections,
incorporated-by-reference risk factors).

**Why this exists:** a demonstration of RAG + tool-using agent + eval-harness
engineering — the three things a "just call the LLM" demo skips, and the three
things that actually separate a toy from a system you could trust in
production.

---

## Architecture

```mermaid
flowchart TD
    A[SEC EDGAR] -->|fetch| B[sec_fetcher.py]
    B -->|raw HTML| C[parser.py]
    C -->|MD&A / Risk Factors / Market Risk / Controls text| D[chunking.py 🆕]
    D -->|chunks + metadata| E[embeddings + vector store 🆕]
    F[User question] --> G[retriever 🆕]
    E --> G
    G -->|top-k chunks| H[agent loop 🆕]
    H -->|calls when needed| I[calculator tool 🆕]
    H -->|generation + citations| J[Answer + chunk-ID citations]
    K[golden_set.json 🆕] --> L[eval harness 🆕]
    J --> L
    G --> L
    L -->|retrieval hit-rate, correctness, groundedness| M[eval report]
```

The pipeline has two halves: **ingestion** (fetch → parse → chunk → embed →
index — runs once per filing, no LLM needed except the embedding call) and
**query time** (retrieve → agent loop → generate → cite — runs per question).
Keeping these separate matters for the eval harness: a wrong answer is either
a retrieval failure or a generation failure, and you can only tell which if
the two stages are logged independently.

---

## File-by-file

### Ingestion layer (built, validated against NVDA/MRVL/AAOI/MU)

| File | Purpose | Technical notes | Status |
|---|---|---|---|
| [`sec_fetcher.py`](sec_fetcher.py) | Ticker → CIK → 10-Q filing list → raw HTML download | Free EDGAR JSON API, no key required (just a descriptive `User-Agent` header — EDGAR throttles generic ones). Rate-limited to ≤10 req/s. | ✅ Working |
| [`parser.py`](parser.py) | HTML → plain text → extract MD&A / Risk Factors / Market Risk / Controls sections | BeautifulSoup strips tags; regex finds `Item N` headers. **Fixed bug:** originally matched the table-of-contents entry instead of the real section body — now scans all matches and takes the first one followed by ≥300 real chars, skipping short TOC hits. | ✅ Working — validated on all 4 tickers |

### To be built (Day 1 remainder → Day 3)

| File | Purpose | Technical notes | Status |
|---|---|---|---|
| `chunking.py` 🆕 | Split each extracted section into retrieval-sized units, tagged with metadata (ticker, quarter, section, chunk index) | Decision pending: fixed-token windows vs. section/paragraph-aware splitting. See "What RAG means here" below. | 🆕 Day 1 |
| `embeddings.py` / `retriever.py` 🆕 | Embed every chunk once; embed each query at ask-time; similarity search (+ optional hybrid/rerank later) | FAISS or Chroma for the vector index — either is fine at this scale; the real decision is chunking + retrieval strategy, not the store. | 🆕 Day 1 |
| `rag.py` 🆕 | Retrieve top-k chunks for a question → build a grounded prompt → generate an answer with per-claim chunk-ID citations | Citations enforced via structured output (a `citations` field constrained to IDs that were actually retrieved), not just requested in prose — makes fabricated citations structurally impossible to slip through unnoticed. | 🆕 Day 2 |
| `tools.py` 🆕 | Calculator tool (YoY growth, CAGR, margin delta, etc.) + the agent loop that decides retrieve vs. calculate vs. answer | Narrow, named tool functions rather than a general code-exec tool — auditable, and pushes arithmetic off the LLM (which is unreliable at exact math) onto deterministic code. | 🆕 Day 3 |

### Eval layer (Day 4-6 — the part that makes this a system, not a demo)

| File | Purpose | Technical notes | Status |
|---|---|---|---|
| `eval/golden_set.json` 🆕 | 15-20 hand-written Q&A pairs: lookup, single-hop calculation, multi-hop, and adversarial/negative cases | Written *before* running the agent against them — grading the agent against its own output isn't an eval. Includes at least one "data isn't there, say so" case (e.g. AAOI's incorporated-by-reference risk factors). | 🆕 Day 4 |
| `eval/harness.py` 🆕 | Runs the golden set through the pipeline and scores three *separate* things: retrieval hit-rate, answer correctness (LLM-as-judge), groundedness (does every claim trace to a retrieved chunk) | Retrieval and generation metrics reported separately — a wrong answer could be either failure mode, and conflating them makes the system undebuggable. | 🆕 Day 5 |

### Existing files that need rework, not reuse-as-is

| File | Why it doesn't carry over directly |
|---|---|
| [`analyzer.py`](analyzer.py) | Built for single-shot narrative-drift comparison (whole section → Claude → structured sentiment/theme JSON), not retrieval-grounded Q&A. The Claude-calling patterns (streaming, prompt caching, adaptive thinking) are reusable *style*, but the prompts/schema are the wrong shape for RAG. Bug already fixed (`market_gap_hypothesis` KeyError) in case any of it is salvaged. |
| [`storage.py`](storage.py) | JSON-per-quarter persistence fits drift tracking, not a chunk-indexed vector store. Vector store handles persistence differently (index files, not one JSON per document). |
| [`main.py`](main.py) | CLI commands (`analyze`, `drift`, `watchlist`) map to the old pipeline. Will need a new command surface (`ask <ticker> "<question>"`, `eval`) once `rag.py`/`tools.py`/`eval/` exist. |

---

## What the RAG component actually is, concretely

"RAG" (Retrieval-Augmented Generation) is not a library or a single file — it's
the pattern of **grounding an LLM's answer in retrieved text instead of its
own memory**, and in this project it spans three of the files above working
together:

1. **Retrieval** (`chunking.py` + `embeddings.py`/`retriever.py`) — the 10-Q
   text gets split into chunks and embedded *once*, ahead of time, into a
   vector index. At question time, the question itself gets embedded and
   compared against that index to pull back the most relevant chunks (top-k).
   This is the "R" — it's how the system finds the right few thousand
   characters out of a 40,000-character filing instead of stuffing the whole
   document into every prompt.

2. **Augmentation** — those retrieved chunks get inserted into the prompt
   *as context*, alongside the user's question. This is the step that makes
   it "retrieval-**augmented**" rather than just retrieval: the LLM's answer
   is now conditioned on specific filing text you handed it, not on whatever
   it happened to learn about NVDA during training (which is stale, and for
   a specific quarter's filing, was never in training data at all).

3. **Generation** (`rag.py`) — the LLM reads the augmented prompt and
   produces an answer, with citations tying each claim back to a specific
   retrieved chunk ID.

**Why this matters for your interview story:** without RAG, asking an LLM
"what did NVDA say about supply constraints last quarter" gets you either a
refusal (no training data on a specific unreleased filing) or a hallucinated,
plausible-sounding-but-wrong answer. RAG is the mechanism that makes the
answer *verifiable* — every claim can be traced to a chunk ID, and the eval
harness can check that trace, rather than trusting the model's word for it.

The **agent** part (`tools.py`, Day 3) sits on top of this: instead of a
single fixed retrieve→generate call, the LLM decides, per question, whether
it needs to retrieve (more), calculate, or has enough to answer — which is
what lets it handle "what was NVDA's YoY revenue growth" (retrieve two
quarters' figures, then compute) instead of only single-hop lookups.
