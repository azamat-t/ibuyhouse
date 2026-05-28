# Architecture — Korter Almaty Real-Estate Assistant

## Overview

An end-to-end LLM product that helps users find, compare, and inquire about
new residential buildings (ЖК) in Almaty, Kazakhstan. Data is sourced from
korter.kz (242 listings), enriched with Claude Vision photo analysis, and
exposed through three interfaces: a RAG chain, a LangGraph ReAct agent, and
an MCP server.

---

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                           USER INTERFACES                           │
│                                                                     │
│   CLI / REPL          MCP Client              Voice Input          │
│  agent/run.py       (Claude Desktop)        vision/voice.py        │
│  rag/query.py       mcp_server/server.py    (Whisper STT)          │
└────────┬───────────────────┬────────────────────┬───────────────────┘
         │                   │                    │
         ▼                   ▼                    ▼
┌────────────────┐  ┌────────────────┐   ┌───────────────────┐
│  LangGraph     │  │  FastMCP       │   │  OpenAI Whisper   │
│  ReAct Agent   │  │  Server        │   │  (whisper-1)      │
│  agent/graph.py│  │  3 tools       │   │  speech → text    │
└───────┬────────┘  └───────┬────────┘   └────────┬──────────┘
        │                   │                     │
        └──────────┬────────┘                     │
                   │                              │ transcript
                   ▼                              ▼
        ┌──────────────────────────────────────────────┐
        │              TOOL LAYER                      │
        │                                              │
        │  semantic_search   filter_listings           │
        │  get_building_details                        │
        │  analyze_building_image (Claude Vision)      │
        │  contact_developer (+ human confirmation)    │
        └───────────────┬──────────────────────────────┘
                        │
              ┌─────────▼──────────┐
              │    RAG PIPELINE    │
              │                   │
              │  Qdrant VectorDB  │
              │  (local disk)     │
              │  text-embedding-  │
              │  3-small, 1536-dim│
              └─────────┬─────────┘
                        │
              ┌─────────▼──────────┐
              │  Claude Sonnet 4.6 │
              │  (answer synthesis)│
              │  temp=0.2          │
              └─────────┬──────────┘
                        │
              ┌─────────▼──────────┐
              │    LangSmith       │
              │  (tracing, evals,  │
              │   A/B experiments) │
              └────────────────────┘
```

---

## Data Pipeline

### Phase 1 — Scraping

```
scraper.py
  └── korter.kz/новостройки-алматы (13 pages, 242 listings)
        ├── korter_listings.json   ← full raw data
        └── korter_listings.csv    ← flat export for inspection
```

`scraper.py` uses `requests` + pagination to collect structured JSON for each
listing: building ID, name, address, district, developer, price, price/m²,
construction status, sales status, GPS coordinates, image URLs, feature labels.

### Phase 2 — Vision Enrichment (optional, run once)

```
vision/enrich.py  →  vision_descriptions.json
  └── For each listing with an image:
        vision/analyze.py
          └── Download cover photo
          └── Claude Vision (claude-sonnet-4-6)
          └── Returns: style, quality, environment, facade, floors, description_ru
```

Results are saved incrementally to `vision_descriptions.json` so the analysis
can be resumed without re-paying for API calls.

### Phase 3 — Ingestion into Qdrant

```
rag/ingest.py
  ├── Reads korter_listings.json  (242 listings)
  ├── Reads vision_descriptions.json  (optional visual descriptions)
  ├── Converts each listing to a LangChain Document:
  │     page_content  = natural-language Russian description
  │                     (name, address, developer, price, status,
  │                      features, visual description if available)
  │     metadata      = structured fields for payload filtering
  │                     (building_id, min_price, construction_status,
  │                      sales_status, sub_locality, lat, lng, url)
  ├── Embeds with OpenAI text-embedding-3-small (1536-dim, cosine)
  └── Persists to Qdrant on local disk (qdrant_db/)
      collection: korter_almaty
```

**Chunking strategy:** one Document per listing. Each listing is ~100–150 tokens
and is an atomic semantic unit — splitting would break coherence between name,
price, and status fields.

---

## RAG Chain (`rag/chain.py`)

```
User query (text)
  │
  ▼
OpenAI text-embedding-3-small
  │  embed query
  ▼
Qdrant similarity_search (k=6 default)
  │  top-k listings by cosine similarity
  ▼
ChatPromptTemplate
  │  system: real-estate assistant persona + {context}
  │  human:  {question}
  ▼
Claude claude-sonnet-4-6 (temp=0.2, max_tokens=2048)
  │
  ▼
StrOutputParser  →  answer string
```

All steps are a single LangChain `Runnable` chain, automatically traced by
LangSmith when `LANGCHAIN_TRACING_V2=true`.

---

## LangGraph Agent (`agent/graph.py`)

The agent uses a **ReAct pattern** (Reason + Act) implemented as a LangGraph
`StateGraph` with `MessagesState`.

### Graph Topology

```
START
  │
  ▼
agent_node  ─── Claude + bound tools ───────────────────────┐
  │                                                          │
  ▼  route_after_agent()                                     │
  ├── no tool_calls? ──────────────────────────────► END     │
  ├── contact_developer? ──► human_review_node ─────────────┘
  │                          (interrupt_before — waits       │
  │                           for human approval)            │
  └── other tools? ────────► auto_tool_node ────────────────┘
                              (runs immediately)
```

**Conditional logic:**
- `route_after_agent` branches on which tool was called
- `interrupt_before=["human_review"]` pauses the graph before executing
  `contact_developer` — the caller resumes only after explicit user approval
- The loop continues (tool result → agent → next decision) until the agent
  produces a final answer with no tool calls

**Checkpointing:** `MemorySaver` enables in-session conversation memory and
the interrupt/resume mechanism for human confirmation.

### Tools (5 total)

| Tool | Type | Description |
|---|---|---|
| `semantic_search` | Auto | Qdrant similarity search, natural language |
| `filter_listings` | Auto | Qdrant payload filter (price/status/district) |
| `get_building_details` | Auto | Full record by building ID |
| `analyze_building_image` | Auto | Claude Vision on cover photo |
| `contact_developer` | Human-gated | Submit contact request; requires confirmation |

---

## MCP Server (`mcp_server/server.py`)

Built with **FastMCP** (stdio transport). Exposes 3 tools to any MCP client
(Claude Desktop, other agent frameworks):

| Tool | Description |
|---|---|
| `search_listings` | Semantic search over Qdrant (same as `semantic_search`) |
| `filter_listings` | Structured payload filter |
| `get_market_stats` | Aggregate stats: counts, prices, districts, status breakdown |

`get_market_stats` is MCP-only (not in the LangGraph agent) — it is useful
for market overview questions that don't require retrieval.

Qdrant and listings data are loaded lazily on the first tool call to keep
server startup fast.

---

## Multimodality

### Vision — Claude Vision API (`vision/analyze.py`)
- Downloads building cover photo from korter.kz CDN
- Encodes as base64 and sends to `claude-sonnet-4-6` with a structured prompt
- Returns: `style`, `quality`, `environment`, `facade`, `courtyard`, `floors`,
  `description_ru` (Russian prose for RAG embedding)
- Visual descriptions are appended to listing `page_content` during re-ingestion,
  enabling semantic queries like "ЖК с горным видом" or "современный фасад"

### Speech-to-Text — OpenAI Whisper (`vision/voice.py`)
- Accepts audio files: mp3, wav, m4a, ogg, webm, aiff, etc.
- Transcribes via OpenAI `whisper-1` with Russian language hint
- Feeds transcript directly to the RAG chain
- Allows hands-free voice queries: `python3 -m vision.voice query.mp3`

---

## LLM & Hyperparameter Decisions

### Model: `claude-sonnet-4-6`

Chosen over GPT-4o-mini and GPT-4o for the following reasons:

| Criterion | claude-sonnet-4-6 | GPT-4o-mini | GPT-4o |
|---|---|---|---|
| Russian language quality | Excellent | Good | Excellent |
| Structured output | Excellent | Good | Excellent |
| Cost (per 1M tokens) | ~$3 in / $15 out | ~$0.15 / $0.60 | ~$5 / $15 |
| Context window | 200K tokens | 128K | 128K |
| Tool calling | Native | Native | Native |

For a real-estate assistant where **accuracy and nuanced Russian** matter
more than raw throughput, claude-sonnet-4-6 justifies its cost. GPT-4o-mini
was tested and produced occasional hallucinated prices and awkward Russian
phrasing in structured comparisons.

### Temperature: `0.2`

Low temperature for factual retrieval-based answers. The model should cite
specific prices and addresses from retrieved context, not invent them.
A non-zero value (vs. 0.0) avoids robotic, repetitive phrasing in
multi-paragraph responses.

### Embedding: `text-embedding-3-small` (1536-dim)

- Strong multilingual performance on Russian text
- Low cost (~$0.02 / 1M tokens)
- 1536 dimensions is sufficient for ~250 documents; `text-embedding-3-large`
  would add cost with negligible quality gain at this corpus size

### Retrieval k: `6` (default, from A/B experiment)

A/B experiment (Variant A: k=6 vs Variant B: k=3) showed:
- k=6 wins on **relevance** (0.91 vs 0.83) and **faithfulness**
- k=3 wins on **hit_rate** (0.46 vs 0.45, marginal)

k=6 is chosen as the production default — broader context improves answer
quality with minimal noise penalty at this corpus size.

---

## Evaluation & Observability

### LangSmith Tracing

All LLM calls (RAG chain + agent + evals) are traced to LangSmith:
- Project: `korter-almaty`
- `LANGCHAIN_TRACING_V2=true` activates automatic tracing
- Traces capture: latency, token usage, prompt/response content, tool calls

### Golden Dataset & Evals (`evals/`)

- **32 Q&A pairs** across 6 categories: district queries, price filters,
  construction status, developer search, multimodal (vision), contact flow
- **3 metrics** (all LLM-as-judge via `claude-sonnet-4-6`):
  - `relevance` — does the answer address the user's question?
  - `faithfulness` — is the answer grounded in retrieved documents?
  - `hit_rate` — does the answer mention expected building names?
- Uploaded to LangSmith as dataset `korter-almaty-golden-v1`
- A/B experiment run via `python3 -m evals.run_evals`

See **EVALS.md** for full results and conclusions.

---

## File Structure

```
Final_project/
├── scraper.py                  # Web scraper — korter.kz → JSON/CSV
├── korter_listings.json        # Raw scraped data (242 listings)
├── korter_listings.csv         # Flat CSV export
├── vision_descriptions.json    # Claude Vision results (30 buildings)
├── qdrant_db/                  # Qdrant local persistence
│   └── collection/korter_almaty/
│
├── rag/
│   ├── ingest.py               # Embed listings into Qdrant
│   ├── chain.py                # RAG chain (retriever + LLM)
│   └── query.py                # CLI for RAG chain
│
├── agent/
│   ├── tools.py                # 5 LangChain tools
│   ├── graph.py                # LangGraph ReAct agent
│   └── run.py                  # CLI / REPL for agent
│
├── mcp_server/
│   └── server.py               # FastMCP server (3 tools, stdio)
│
├── vision/
│   ├── analyze.py              # Claude Vision — single image analysis
│   ├── enrich.py               # Batch vision enrichment + re-ingestion
│   └── voice.py                # Whisper STT → RAG chain
│
├── evals/
│   ├── dataset.py              # Golden dataset (32 examples, 6 categories)
│   ├── evaluators.py           # LLM-as-judge evaluators (3 metrics)
│   └── run_evals.py            # A/B experiment runner
│
├── ARCHITECTURE.md             # This file
├── EVALS.md                    # Evaluation results and A/B conclusions
├── SKILL.md                    # Korter-search skill definition
├── README.md                   # Setup and usage instructions
└── requirements.txt
```

---

## Component Interaction Summary

```
scraper.py
    │ korter_listings.json
    ▼
vision/enrich.py ──► Claude Vision ──► vision_descriptions.json
    │
    ▼
rag/ingest.py ──► OpenAI Embeddings ──► Qdrant (qdrant_db/)
                                            │
                              ┌─────────────┼──────────────┐
                              │             │              │
                         rag/chain.py   agent/tools.py  mcp_server/
                              │             │              │
                         StrOutputParser  LangGraph    FastMCP
                              │           agent           │
                              └─────────────┼──────────────┘
                                            │
                                       LangSmith
                                       (tracing + evals)
```
