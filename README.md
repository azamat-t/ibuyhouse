# Korter Almaty — Real-Estate Assistant

LLM-powered assistant for searching and analysing new residential buildings (ЖК)
in Almaty, Kazakhstan. Data sourced from [korter.kz](https://korter.kz) (242 listings).

## Features

- **RAG pipeline** — semantic search over 242 listings via Qdrant + OpenAI embeddings
- **LangGraph agent** — ReAct loop with 5 tools, human confirmation for contact requests
- **MCP server** — 3 tools exposable to Claude Desktop or any MCP client
- **Multimodality** — Claude Vision analysis of building photos + OpenAI Whisper voice queries
- **Web frontend** — Streamlit app with chat, market stats, and voice input
- **Evals** — 32-example golden dataset, 3 metrics, A/B experiment (k=6 vs k=3)
- **Observability** — full LangSmith tracing on all LLM calls

---

## Prerequisites

- Python 3.11+
- API keys: Anthropic, OpenAI, LangSmith

---

## Installation

```bash
git clone <repo-url>
cd Final_project
pip install -r requirements.txt
```

---

## Configuration

Copy `.env.example` to `.env` and fill in your keys:

```bash
cp .env.example .env
```

```env
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...

LANGCHAIN_API_KEY=ls__...
LANGCHAIN_TRACING_V2=true
LANGCHAIN_PROJECT=korter-almaty
```

---

## Quick Start

### 1. Scrape listings (optional — data already included)

```bash
python3 scraper.py
# Produces: korter_listings.json, korter_listings.csv
```

### 2. Enrich with vision descriptions (optional)

```bash
# Analyze first 30 building photos with Claude Vision
python3 -m vision.enrich

# Analyze all 242 (takes ~15 min, costs ~$0.50)
python3 -m vision.enrich --all
```

### 3. Ingest into Qdrant (run once)

```bash
python3 -m rag.ingest
# Creates: qdrant_db/  (local vector database)
```

### 4a. Run the Next.js frontend (recommended)

```bash
# Terminal 1 — FastAPI backend
uvicorn api.server:app --reload --port 8000

# Terminal 2 — Next.js dev server
cd frontend
npm install
npm run dev
# Opens at http://localhost:3000
```

### 4b. Run the Streamlit frontend (alternative)

```bash
streamlit run app.py
# Opens at http://localhost:8501
```

---

## Other Interfaces

### RAG chain (CLI)

```bash
python3 -m rag.query "ЖК до 20 млн, уже сданные"
python3 -m rag.query "Что строит BAZIS-A?" --k 6
```

### LangGraph agent (CLI / REPL)

```bash
# Single question
python3 -m agent.run "Новостройки в Медеуском районе до 30 млн"

# Interactive REPL
python3 -m agent.run
```

The agent supports multi-step reasoning, building image analysis, and
contact requests with human confirmation.

### Voice query

```bash
# Generate a test audio file on macOS
say -v Milena "Какие ЖК уже сданы в Медеуском районе?" -o query.aiff

# Transcribe and query
python3 -m vision.voice query.aiff
python3 -m vision.voice query.mp3 --k 6

# Transcribe only
python3 -m vision.voice query.mp3 --transcribe-only
```

### MCP server

```bash
python3 mcp_server/server.py
```

To register in Claude Desktop, add to `~/.config/claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "korter": {
      "command": "python3",
      "args": ["/absolute/path/to/Final_project/mcp_server/server.py"]
    }
  }
}
```

---

## Evaluations

```bash
# Full A/B experiment (k=6 vs k=3) + upload golden dataset to LangSmith
python3 -m evals.run_evals

# Quick smoke test (10 examples)
python3 -m evals.run_evals --quick

# A/B only (skip dataset re-upload)
python3 -m evals.run_evals --ab-only
```

Results are traced in LangSmith under project `korter-almaty`.
See [EVALS.md](EVALS.md) for full results and conclusions.

---

## Project Structure

```
Final_project/
├── app.py                  # Streamlit web frontend
├── scraper.py              # Web scraper — korter.kz → JSON/CSV
│
├── rag/
│   ├── ingest.py           # Embed listings into Qdrant (run once)
│   ├── chain.py            # RAG chain: retriever + Claude
│   └── query.py            # CLI for RAG chain
│
├── agent/
│   ├── tools.py            # 5 LangChain tools
│   ├── graph.py            # LangGraph ReAct agent
│   └── run.py              # CLI / REPL for agent
│
├── mcp_server/
│   └── server.py           # FastMCP server (3 tools, stdio)
│
├── vision/
│   ├── analyze.py          # Claude Vision — single image analysis
│   ├── enrich.py           # Batch vision enrichment + re-ingestion
│   └── voice.py            # Whisper STT → RAG chain
│
├── evals/
│   ├── dataset.py          # Golden dataset (32 examples, 6 categories)
│   ├── evaluators.py       # LLM-as-judge evaluators (3 metrics)
│   └── run_evals.py        # A/B experiment runner
│
├── ARCHITECTURE.md         # System design and technical decisions
├── EVALS.md                # Evaluation results and A/B conclusions
└── SKILL.md                # Korter-search skill definition
```

---

## Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full system design, data flow,
LLM selection rationale, and hyperparameter decisions.

---

## Notes

- Only **one process** can open `qdrant_db/` at a time (file lock).
  Do not run the Streamlit app and the MCP server simultaneously.
- Re-run `python3 -m rag.ingest --force` after running `vision/enrich.py`
  to rebuild the index with visual descriptions.
