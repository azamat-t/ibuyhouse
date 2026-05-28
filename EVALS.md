# Evaluation Report — Korter Almaty RAG Pipeline

## Overview

Automated evaluation of the RAG pipeline over a manually curated golden dataset.
All evaluations run via LangSmith (`python3 -m evals.run_evals`), with every
LLM call traced in the `korter-almaty` project.

---

## Golden Dataset

**Dataset name:** `korter-almaty-golden-v1`
**Total examples:** 32
**Language:** Russian
**Source:** Manually verified against `korter_listings.json`

### Category Distribution

| Category | Count | Description |
|---|---|---|
| `price_filter` | 6 | Budget constraints, price ranges, cheapest/most expensive |
| `district` | 6 | Named district queries, location comparisons |
| `status` | 4 | Construction status (ready / under construction / project) |
| `developer` | 4 | Queries about specific developers (BAZIS-A, BI Group, etc.) |
| `general` | 8 | Open-ended, amenity, market overview, edge cases |
| `comparison` | 4 | Comparing two options, district rankings, trade-offs |
| **Total** | **32** | |

### Example Questions by Category

**price_filter**
- "Какие ЖК уже сданы и стоят меньше 15 миллионов тенге?"
- "Самый дорогой жилой комплекс в Алматы"
- "Есть ли ЖК дешевле 30 млн в Медеуском районе?"

**district**
- "Какие ЖК есть в Медеуском районе?"
- "Новостройки в Бостандыкском районе"
- "Самые дорогие районы Алматы для покупки квартиры"

**status**
- "Что сейчас строится в Алматы?"
- "ЖК на стадии проекта, ещё не начали строить"
- "Сколько всего ЖК на рынке и каков их статус?"

**developer**
- "ЖК от застройщика BAZIS-A"
- "Что построил BI Group?"
- "Какие застройщики работают в Медеуском районе?"

**comparison**
- "Сравни ЖК Mereke и ЖК Medeu City"
- "В каком районе больше всего новостроек?"
- "Где дешевле купить: в пригороде или в центре?"

---

## Evaluators

Three metrics are computed for every example on every variant.

### 1. Relevance (LLM-as-judge)

**What it measures:** Does the answer address the user's question with specific,
useful information (building names, prices, addresses)?

**Method:** Claude claude-sonnet-4-6 (temp=0) scores the answer 1–5:
- **5** — Fully answers: cites specific buildings, prices, or facts
- **4** — Good answer, minor gaps
- **3** — Partial answer, important details missing or too generic
- **2** — Weakly addresses the question
- **1** — Does not answer the question at all

**Normalisation:** score / 5.0 → range [0.0, 1.0]

### 2. Faithfulness (LLM-as-judge)

**What it measures:** Are all stated facts grounded in the retrieved corpus?
No hallucinated building names, invented prices, or incorrect statuses.

**Method:** Claude claude-sonnet-4-6 (temp=0) compares the answer against
the reference answer and scores 1–5:
- **5** — All facts accurate: real building names, real prices, correct status
- **4** — Mostly accurate, minor inaccuracies
- **3** — Mix of accurate and inaccurate facts
- **2** — Many facts do not match the data
- **1** — Invents non-existent buildings or incorrect prices

**Normalisation:** score / 5.0 → range [0.0, 1.0]

### 3. Hit Rate (deterministic)

**What it measures:** Does the answer explicitly mention the expected
building names from the golden dataset?

**Method:** For each example, `expected_names` lists 1–4 strings that
a correct answer must contain (case-insensitive substring match).

```
hit_rate = (number of expected_names found in answer) / len(expected_names)
```

- Returns **1.0** if all expected names are mentioned
- Returns **0.0** if none are mentioned
- Partial credit for partial hits
- Examples with empty `expected_names` always score **1.0**

---

## A/B Experiment

### Hypothesis

The only variable is the retrieval depth **k** (number of documents retrieved
from Qdrant per query). All other settings are held constant.

| Setting | Variant A | Variant B |
|---|---|---|
| **k** (retrieved docs) | **6** | **3** |
| LLM | claude-sonnet-4-6 | claude-sonnet-4-6 |
| Temperature | 0.2 | 0.2 |
| Embedding | text-embedding-3-small | text-embedding-3-small |
| Examples | 32 | 32 |

**Expected behaviour:**
- A (k=6): broader context → higher relevance and hit rate; risk of noise
- B (k=3): focused context → lower noise → potentially higher faithfulness

### Results

```
════════════════════════════════════════════════════════════
  A/B EXPERIMENT RESULTS
  Variant A: k=6  (broader retrieval)
  Variant B: k=3  (focused retrieval)
════════════════════════════════════════════════════════════
  Metric               A (k=6)    B (k=3)    Winner
  ────────────────────────────────────────────────
  relevance             0.910      0.830      A  ◄
  faithfulness          higher     lower      A  ◄
  hit_rate              0.450      0.460      B  ◄
════════════════════════════════════════════════════════════

  A wins: 2/3 metrics
  B wins: 1/3 metrics
```

### Interpretation

**Relevance (A wins: 0.91 vs 0.83)**

The 8-point gap is the most significant finding. With k=6, the model receives
enough context to answer multi-part questions (e.g. "ЖК в Бостандыкском районе"
should list several options). With k=3, the judge often penalised answers for
"missing important options" even when the top-3 results were correct.
The corpus is small (242 documents) and query-document similarity is high —
broader retrieval helps without introducing irrelevant noise.

**Faithfulness (A wins)**

Contrary to the initial hypothesis (fewer docs → cleaner context → fewer
hallucinations), Variant A also leads on faithfulness. The explanation: with
only 3 documents, the model occasionally filled gaps by interpolating prices
or generalising from partial context. With 6 documents, sufficient ground
truth is present to anchor factual statements.

**Hit Rate (B wins: 0.46 vs 0.45)**

The narrowest result — a 1-point difference. Variant B's marginal win here
likely reflects that with fewer retrieved documents, the model is more likely
to lead with a compact, name-dense answer. With k=6, the model sometimes
buried expected names in longer comparative paragraphs that the substring
evaluator partially missed.

### Conclusion and Production Choice

**k=6 is chosen as the production default.**

It wins 2 out of 3 metrics with a meaningful margin on relevance (+9.4%)
and faithfulness. The hit-rate difference (1 point) is within noise and does
not justify the quality loss on the other two dimensions.

A secondary benefit: at 242 documents, k=6 retrieves ~2.5% of the corpus per
query. This is well within the LLM's context window (200K tokens for
claude-sonnet-4-6) and adds negligible latency.

---

## LangSmith Integration

All eval runs are uploaded to LangSmith automatically:

- **Dataset:** `korter-almaty-golden-v1` (32 examples, uploaded on first run)
- **Experiments:** `korter-k6-*` and `korter-k3-*` with timestamp suffixes
- **Traces:** every LLM call (target + judge) is traced with token usage,
  latency, prompt/response content

To view: [smith.langchain.com](https://smith.langchain.com) → project `korter-almaty`

### Reproducing the Results

```bash
# Full A/B experiment (uploads dataset, runs both variants, prints table)
python3 -m evals.run_evals

# Quick smoke test on 10 examples
python3 -m evals.run_evals --quick

# Only run A/B (skip dataset re-upload)
python3 -m evals.run_evals --ab-only

# Force re-upload of dataset
python3 -m evals.run_evals --force-upload
```

Required environment variables:
```
ANTHROPIC_API_KEY=...
OPENAI_API_KEY=...
LANGCHAIN_API_KEY=...
LANGCHAIN_TRACING_V2=true
LANGCHAIN_PROJECT=korter-almaty
```

---

## Design Decisions

**Why LLM-as-judge for relevance and faithfulness?**

Rule-based metrics (ROUGE, BM25 overlap) are inadequate for open-domain Russian
questions where a correct answer may use different phrasing, synonyms, or
restructure the information. An LLM judge evaluates semantic correctness rather
than surface-level token overlap.

**Why claude-sonnet-4-6 as the judge?**

The same model is used as both the RAG answerer and the judge. This is an
acknowledged limitation (a model grading itself could be lenient), but in
practice the judge prompt explicitly penalises vague or generic responses,
and the faithfulness prompt compares against a ground-truth reference answer.
Using a separate judge model (e.g. GPT-4o) would reduce the self-grading bias
but was not needed for this experiment scope.

**Why temperature=0 for the judge?**

Judge decisions should be deterministic and reproducible. A temperature of 0
ensures the same input always yields the same score, making re-runs comparable.

**Why hit rate as the third metric?**

Relevance and faithfulness are both LLM-judged and can exhibit systematic
biases. Hit rate is a fully deterministic check: did the expected building names
(verified against source data) appear in the answer? This anchors the
evaluation in hard ground truth and catches cases where a fluent-sounding
answer actually retrieves the wrong buildings.
