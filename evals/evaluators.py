"""
LLM-as-judge evaluators for the Korter RAG pipeline.

Three evaluators:
  relevance    — Does the answer address the user's question? (1–5)
  faithfulness — Is the answer grounded in real data (no hallucination)? (1–5)
  hit_rate     — Do the expected building names appear in the answer? (0 or 1)

Relevance and faithfulness use Claude claude-sonnet-4-6 as judge.
Hit rate is a deterministic string-match check.
"""

from langchain_anthropic import ChatAnthropic
from langsmith.schemas import Example, Run

_judge: ChatAnthropic | None = None


def _get_judge() -> ChatAnthropic:
    global _judge
    if _judge is None:
        _judge = ChatAnthropic(model="claude-sonnet-4-6", temperature=0)
    return _judge


def _parse_score(text: str, low: int = 1, high: int = 5) -> float:
    """Extract first integer in [low, high] from judge response."""
    import re
    numbers = re.findall(r"\b([1-5])\b", text)
    if numbers:
        return float(numbers[0])
    return float(low)


# ── Evaluator 1: Relevance ─────────────────────────────────────────────────

RELEVANCE_PROMPT = """Оцени, насколько хорошо ответ отвечает на вопрос пользователя.

Вопрос: {question}

Ответ:
{answer}

Критерии оценки (1–5):
5 — Полностью отвечает на вопрос: называет конкретные ЖК, цены или факты.
4 — Хорошо отвечает, небольшие пропуски.
3 — Частично отвечает, но есть важные пропуски или общие фразы.
2 — Слабо отвечает, уходит от темы.
1 — Не отвечает на вопрос вовсе.

Ответь ТОЛЬКО одной цифрой от 1 до 5."""


def relevance_evaluator(run: Run, example: Example) -> dict:
    answer = (run.outputs or {}).get("answer", "")
    question = (example.inputs or {}).get("question", "")

    prompt = RELEVANCE_PROMPT.format(question=question, answer=answer[:2000])
    response = _get_judge().invoke(prompt)
    score = _parse_score(response.content)

    return {"key": "relevance", "score": score / 5.0, "comment": f"raw={score}"}


# ── Evaluator 2: Faithfulness ──────────────────────────────────────────────

FAITHFULNESS_PROMPT = """Оцени, насколько ответ основан на реальных данных и не содержит галлюцинаций.

Контекст: ответ должен давать информацию о новостройках Алматы с korter.kz.

Вопрос: {question}

Ответ:
{answer}

Эталонный ответ (краткий):
{reference}

Критерии оценки (1–5):
5 — Все факты точны: реальные названия ЖК, реальные цены, корректный статус строительства.
4 — Почти точно, небольшие неточности.
3 — Смешаны точные и неточные факты.
2 — Многие факты не соответствуют реальности.
1 — Выдумывает несуществующие ЖК или некорректные цены.

Ответь ТОЛЬКО одной цифрой от 1 до 5."""


def faithfulness_evaluator(run: Run, example: Example) -> dict:
    answer = (run.outputs or {}).get("answer", "")
    question = (example.inputs or {}).get("question", "")
    reference = (example.outputs or {}).get("answer", "")

    prompt = FAITHFULNESS_PROMPT.format(
        question=question, answer=answer[:2000], reference=reference[:500]
    )
    response = _get_judge().invoke(prompt)
    score = _parse_score(response.content)

    return {"key": "faithfulness", "score": score / 5.0, "comment": f"raw={score}"}


# ── Evaluator 3: Hit Rate ──────────────────────────────────────────────────

def hit_rate_evaluator(run: Run, example: Example) -> dict:
    """Binary: did all expected building names appear in the answer?"""
    answer = (run.outputs or {}).get("answer", "").lower()
    expected = (example.metadata or {}).get("expected_names", [])

    if not expected:
        return {"key": "hit_rate", "score": 1.0, "comment": "no expected names specified"}

    hits = [name.lower() for name in expected if name.lower() in answer]
    score = len(hits) / len(expected)

    comment = f"hits={len(hits)}/{len(expected)}: {hits}"
    return {"key": "hit_rate", "score": score, "comment": comment}
