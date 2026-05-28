"""
FastAPI HTTP backend for the Korter Next.js frontend.

Endpoints:
  POST /api/chat   — RAG chain query → JSON answer
  GET  /api/stats  — market statistics from listings JSON
  POST /api/voice  — audio upload → Whisper STT → RAG chain → answer

Run:
  uvicorn api.server:app --reload --port 8000

Note: Qdrant file lock — do not run this alongside another process
that also opens qdrant_db/ (e.g. the Streamlit app or the CLI agent).
"""

import json
import os
import statistics
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()

ROOT = Path(__file__).parent.parent
LISTINGS_PATH = ROOT / "korter_listings.json"

app = FastAPI(title="Korter Almaty API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Lazy-loaded singletons ────────────────────────────────────────────────────

_vectorstore = None
_listings: list | None = None


def get_vectorstore():
    global _vectorstore
    if _vectorstore is None:
        from rag.chain import build_vectorstore
        _vectorstore = build_vectorstore()
    return _vectorstore


def get_chain(k: int = 6):
    from rag.chain import build_chain_from_vectorstore
    return build_chain_from_vectorstore(get_vectorstore(), k=k)


def get_listings() -> list:
    global _listings
    if _listings is None:
        with open(LISTINGS_PATH, encoding="utf-8") as f:
            _listings = json.load(f)
    return _listings


def _find_building_in_question(question: str) -> str | None:
    """Return the first listing name found verbatim in the question, or None."""
    q_lower = question.lower()
    for listing in get_listings():
        name = listing.get("name", "")
        if name and name.lower() in q_lower:
            return name
    return None


# ── Request / Response models ─────────────────────────────────────────────────

class ChatRequest(BaseModel):
    question: str
    k: int = 6


# ── Helpers ───────────────────────────────────────────────────────────────────

_STATUS_RU = {"ready": "Сдан", "construction": "Строится", "project": "Проект"}


def _fmt_listing(l: dict) -> dict:
    p = l.get("minPrice") or 0
    return {
        "id": l.get("buildingId"),
        "name": l.get("name", "—"),
        "price": p,
        "priceLabel": (
            f"{p / 1_000_000_000:.2f} млрд"
            if p >= 1_000_000_000
            else f"{p / 1_000_000:.1f} млн"
        ),
        "status": l.get("constructionStatus", "—"),
        "district": l.get("subLocalityNominative") or "—",
        "url": "https://korter.kz" + l.get("url", ""),
    }


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.post("/api/chat")
async def chat(req: ChatRequest):
    if not req.question.strip():
        raise HTTPException(400, "question is required")
    try:
        answer = get_chain(req.k).invoke(req.question)

        # Enrich with 2GIS reviews when a specific building name is found
        building = _find_building_in_question(req.question)
        if building:
            from agent.twogis import fetch_2gis_reviews
            reviews_block = fetch_2gis_reviews(building)
            answer = f"{answer}\n\n---\n{reviews_block}"

        return {"answer": answer}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/api/stats")
async def stats():
    listings = get_listings()

    total    = len(listings)
    ready    = sum(1 for l in listings if l.get("constructionStatus") == "ready")
    building = sum(1 for l in listings if l.get("constructionStatus") == "construction")
    project  = sum(1 for l in listings if l.get("constructionStatus") == "project")
    on_sale  = sum(1 for l in listings if l.get("salesStatus") == "available")

    prices = sorted(l["minPrice"] for l in listings if l.get("minPrice"))
    n = len(prices)

    district_counts: dict[str, int] = {}
    for l in listings:
        d = l.get("subLocalityNominative") or "Другое / пригород"
        district_counts[d] = district_counts.get(d, 0) + 1

    top_districts = sorted(district_counts.items(), key=lambda x: -x[1])[:10]

    brackets = [
        ("до 20 млн",  0,           20_000_000),
        ("20–40 млн",  20_000_001,  40_000_000),
        ("40–80 млн",  40_000_001,  80_000_000),
        ("80–150 млн", 80_000_001, 150_000_000),
        ("150 млн+",  150_000_001, 9_999_999_999),
    ]

    with_price = [l for l in listings if l.get("minPrice")]

    return {
        "totals": {
            "total": total, "ready": ready,
            "building": building, "project": project, "on_sale": on_sale,
        },
        "prices": {
            "min":    prices[0]             if prices else 0,
            "p25":    prices[int(0.25 * n)] if prices else 0,
            "median": int(statistics.median(prices)) if prices else 0,
            "p75":    prices[int(0.75 * n)] if prices else 0,
            "max":    prices[-1]            if prices else 0,
            "distribution": [
                {"label": label, "count": sum(1 for p in prices if lo <= p <= hi)}
                for label, lo, hi in brackets
            ],
        },
        "districts": [{"name": d, "count": c} for d, c in top_districts],
        "cheapest":       [_fmt_listing(l) for l in sorted(with_price, key=lambda x: x["minPrice"])[:8]],
        "most_expensive": [_fmt_listing(l) for l in sorted(with_price, key=lambda x: -x["minPrice"])[:8]],
    }


@app.post("/api/voice")
async def voice(file: UploadFile = File(...), k: int = 6):
    suffix = Path(file.filename or "audio.mp3").suffix or ".mp3"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name
    try:
        from vision.voice import transcribe
        transcript = transcribe(tmp_path)
        answer = get_chain(k).invoke(transcript)
        return {"transcript": transcript, "answer": answer}
    except Exception as e:
        raise HTTPException(500, str(e))
    finally:
        os.unlink(tmp_path)


class MortgageAdvisorRequest(BaseModel):
    question: str
    user_profile: dict
    eligible_programs: list


_MORTGAGE_SYSTEM = """Ты — эксперт по ипотечному кредитованию в Казахстане.
Отвечай на русском языке. Помоги пользователю выбрать оптимальную ипотечную программу.

Учитывай его профиль:
{profile}

Подходящие программы для него:
{programs}

Правила:
- Давай конкретные советы с цифрами
- Объясняй разницу между программами простым языком
- Если доход недостаточен — предупреди
- Упоминай требования к документам и условиям одобрения
- Если задан общий вопрос — уточни детали (доход, есть ли дети, первичный/вторичный рынок)
- Формула аннуитетного платежа: M = P × r(1+r)^n / ((1+r)^n - 1), где r = ставка/12/100, n = месяцы
"""

@app.post("/api/mortgage-advisor")
async def mortgage_advisor(req: MortgageAdvisorRequest):
    from langchain_anthropic import ChatAnthropic
    from langchain_core.messages import SystemMessage, HumanMessage

    profile_str = "\n".join(f"  {k}: {v}" for k, v in req.user_profile.items())
    programs_str = "\n".join(
        f"  - {p['name']} ({p['bank']}): {p['rate']}%, платёж {p['monthly_payment']:,} ₸/мес, переплата {p['overpay_mln']} млн ₸"
        for p in req.eligible_programs
    ) or "  Нет подходящих программ по заданным параметрам"

    llm = ChatAnthropic(model="claude-sonnet-4-6", temperature=0.3, max_tokens=1024)
    system = _MORTGAGE_SYSTEM.format(profile=profile_str, programs=programs_str)
    response = llm.invoke([SystemMessage(content=system), HumanMessage(content=req.question)])
    return {"answer": response.content}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api.server:app", host="0.0.0.0", port=8000, reload=True)
