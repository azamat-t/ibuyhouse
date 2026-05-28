# Skill: korter-search

## Description

Real-estate search and analysis assistant for new residential buildings (ЖК) in Almaty, Kazakhstan.
Powered by a RAG pipeline over 242 listings scraped from korter.kz, a LangGraph ReAct agent, and
Claude Vision for building photo analysis.

Use this skill whenever the user asks about:
- Buying or comparing apartments / new builds in Almaty
- Price ranges, districts, construction status, or developer reputation
- Visual appearance of a specific building
- Market statistics (median prices, district breakdowns, supply by status)
- Contacting a developer

---

## Triggers

Invoke this skill when the user's message matches **any** of the following patterns:

| Pattern | Examples |
|---|---|
| Mentions new builds / apartments in Almaty | "ЖК в Алматы", "купить квартиру в Алмате", "новостройки Алматы" |
| Asks about a specific district | "Бостандыкский район", "Медеуский", "рядом с горами" |
| Asks for price-based filtering | "до 30 млн тенге", "квартира в бюджете 50 млн" |
| Asks about construction status | "уже сданные дома", "что строится прямо сейчас", "проекты" |
| Wants visual info about a building | "как выглядит ЖК X", "есть ли горный вид", "фасад здания" |
| Wants market overview | "сколько новостроек в Алматы", "средняя цена", "рынок недвижимости" |
| Wants to contact a developer | "хочу позвонить застройщику", "оставить заявку" |
| Voice query mode | user provides an audio file path ending in .mp3/.wav/.m4a etc. |

Do **not** invoke for real estate in other cities, rental queries, secondary market ("вторичка"), or
questions unrelated to residential buildings in Almaty.

---

## Steps

### Step 1 — Classify the query

Determine which tool best fits the request:

| Query type | Tool to use |
|---|---|
| Open-ended / natural language | `semantic_search` (agent) or `search_listings` (MCP) |
| Price range / status / district filters | `filter_listings` (agent or MCP) |
| Full details for a known building ID | `get_building_details` (agent) |
| Visual description of a building | `analyze_building_image` (agent) |
| Market statistics | `get_market_stats` (MCP) |
| Contact request | `contact_developer` (agent — requires human confirmation) |
| Audio file input | `vision.voice` module → transcribe → agent |

### Step 2 — Run the agent or MCP tool

**Via the LangGraph agent (recommended for conversational queries):**
```bash
python3 -m agent.run "<query>"
# or interactive REPL:
python3 -m agent.run
```

**Via the RAG chain (simpler, no tool routing):**
```bash
python3 -m rag.query "<query>"
```

**Via the MCP server (for Claude Desktop or other MCP clients):**
```bash
python3 mcp_server/server.py   # stdio transport
```

**Via voice input:**
```bash
python3 -m vision.voice query.mp3
python3 -m vision.voice query.wav --k 6
```

### Step 3 — Handle multi-tool workflows

The agent may chain multiple tools automatically. Common patterns:

1. **Search then detail:** `semantic_search` finds candidates → user picks one → `get_building_details` returns full record.
2. **Filter then visualise:** `filter_listings` narrows by price/district → user picks → `analyze_building_image` describes the exterior.
3. **Contact flow:** Any tool finds a building → user wants to contact → `contact_developer` is called → **agent pauses for human confirmation** before submitting.

### Step 4 — Human confirmation (contact_developer only)

When `contact_developer` is invoked, the LangGraph graph interrupts at the `human_review` node.
The agent will display the pending action and wait for the user to type `yes` / `да` to proceed,
or anything else to cancel.

---

## Tool Reference

### semantic_search
```
query: str          — natural language query (Russian or English)
k: int = 6          — number of results (max 15)
```
Returns ranked listings with name, address, price, status, and korter.kz URL.

### filter_listings
```
min_price: int?           — minimum price in tenge
max_price: int?           — maximum price in tenge
construction_status: str? — "project" | "construction" | "ready"
sales_status: str?        — "available" | "not_started"
district: str?            — Russian district name (substring match)
limit: int = 10
```

### get_building_details
```
building_id: int   — numeric ID from search/filter results
```

### analyze_building_image
```
building_id: int   — downloads cover photo → Claude Vision → returns style,
                     quality class, surroundings, facade, floor count
```

### contact_developer
```
building_id: int
user_name: str
user_phone: str
```
Triggers `interrupt_before=["human_review"]` in the LangGraph graph.

### get_market_stats (MCP only)
```
group_by: str = "all"   — "all" | "status" | "district" | "price"
```

---

## Example Invocations

**1. Open-ended search**
```
User: Ищу ЖК рядом с горами, бюджет до 50 млн
Agent: [calls semantic_search("ЖК рядом с горами"), then filter_listings(max_price=50000000)]
```

**2. Filter by status and district**
```
User: Покажи сданные дома в Медеуском районе
Agent: [calls filter_listings(construction_status="ready", district="Медеуский")]
```

**3. Visual analysis**
```
User: Как выглядит ЖК Grand Nurly? Есть ли вид на горы?
Agent: [calls semantic_search("Grand Nurly") → gets building_id → calls analyze_building_image(building_id)]
```

**4. Market overview**
```
User: Сколько новостроек сейчас строится в Алматы?
Agent: [calls get_market_stats(group_by="status")]
```

**5. Contact a developer**
```
User: Хочу оставить заявку на ЖК ID 12345, меня зовут Азамат, тел +77001234567
Agent: [calls contact_developer(12345, "Азамат", "+77001234567")]
       → PAUSES → "Подтвердите отправку заявки застройщику ЖК «…»? (да/нет)"
       → User: да
       → Agent resumes, submits request
```

**6. Voice query**
```bash
say -v Milena "Какие ЖК уже сданы в Медеуском районе?" -o query.aiff
python3 -m vision.voice query.aiff
# Output: Transcript: "Какие ЖК уже сданы в Медеуском районе?"
#         [agent runs filter_listings(construction_status="ready", district="Медеуский")]
```

---

## Configuration

Required environment variables (set in `.env`):

```
ANTHROPIC_API_KEY=...       # Claude LLM + Vision (claude-sonnet-4-6)
OPENAI_API_KEY=...          # Embeddings (text-embedding-3-small) + Whisper (whisper-1)
LANGCHAIN_API_KEY=...       # LangSmith tracing
LANGCHAIN_TRACING_V2=true
LANGCHAIN_PROJECT=korter-almaty
```

Qdrant runs locally on disk — no server needed:
```
qdrant_db/    ← auto-created by rag/ingest.py
```

Only one process can open the Qdrant DB at a time (file lock). Do not run the agent
and the MCP server simultaneously from the same directory.

---

## Architecture Context

```
User query (text or audio)
        |
        v
  vision/voice.py          <- Whisper STT (audio only)
        |
        v
  agent/graph.py           <- LangGraph ReAct loop
    |- semantic_search      -> Qdrant vector search (text-embedding-3-small)
    |- filter_listings      -> Qdrant payload filter
    |- get_building_details -> JSON lookup
    |- analyze_building_image -> Claude Vision (claude-sonnet-4-6)
    `- contact_developer    -> interrupt_before human_review
        |
        v
  claude-sonnet-4-6        <- Final answer synthesis (temp=0.2)
        |
        v
  LangSmith                <- Trace logging (project: korter-almaty)
```
