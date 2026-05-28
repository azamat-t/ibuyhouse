"""
Agent tools for the Korter real-estate assistant.

Four tools with distinct responsibilities:
  semantic_search       — embedding-based retrieval for open-ended queries
  filter_listings       — structured Qdrant payload filtering (price, status, district)
  get_building_details  — full record for a single building by ID
  contact_developer     — collect contact request (triggers human confirmation in graph)
"""

import json
import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from langchain_core.tools import tool
from langchain_openai import OpenAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.models import (
    FieldCondition,
    Filter,
    MatchText,
    MatchValue,
    Range,
)

load_dotenv()

_ROOT = Path(__file__).parent.parent
_QDRANT_PATH = _ROOT / "qdrant_db"
_LISTINGS_PATH = _ROOT / "korter_listings.json"
_COLLECTION = "korter_almaty"

CONSTRUCTION_STATUS_RU = {
    "project": "проект",
    "construction": "строится",
    "ready": "сдан",
}
SALES_STATUS_RU = {
    "available": "в продаже",
    "not_started": "продажи не начаты",
}

# Eagerly initialised at import time — one client shared across all threads
_client = QdrantClient(path=str(_QDRANT_PATH))
_vectorstore = QdrantVectorStore(
    client=_client,
    collection_name=_COLLECTION,
    embedding=OpenAIEmbeddings(model="text-embedding-3-small"),
)

with open(_LISTINGS_PATH, encoding="utf-8") as _f:
    _listings_by_id: dict = {item["buildingId"]: item for item in json.load(_f)}


def _get_vectorstore() -> QdrantVectorStore:
    return _vectorstore


def _get_listings() -> dict:
    return _listings_by_id


def _format_listing(b: dict) -> str:
    name = b.get("name", "—")
    address = b.get("address", "—")
    city = (b.get("mainGeoObject") or {}).get("name", "Алматы")
    sub = b.get("subLocalityNominative") or ""
    loc_str = f"{sub}, {city}" if sub else city

    devs = b.get("developers") or []
    dev_names = ", ".join(d.get("name", "") for d in devs) if devs else "не указан"

    min_price = b.get("minPrice")
    min_sqm = b.get("minPriceSqm")
    price_str = f"{min_price:,} тг".replace(",", " ") if min_price else "не указана"
    sqm_str = f"{min_sqm:,} тг/м²".replace(",", " ") if min_sqm else "не указана"

    c_status = CONSTRUCTION_STATUS_RU.get(b.get("constructionStatus"), b.get("constructionStatus") or "—")
    s_status = SALES_STATUS_RU.get(b.get("salesStatus"), b.get("salesStatus") or "—")
    url = "https://korter.kz" + b.get("url", "")

    lines = [
        f"**{name}** (ID: {b.get('buildingId')})",
        f"Адрес: {address}, {loc_str}",
        f"Застройщик: {dev_names}",
        f"Цена от: {price_str} | За м²: {sqm_str}",
        f"Статус строительства: {c_status} | Продажи: {s_status}",
        f"Ссылка: {url}",
    ]

    feature_labels = b.get("featureLabels") or []
    labels = b.get("labels") or []
    all_labels = feature_labels + labels
    if all_labels:
        label_str = ", ".join(
            lbl.get("label", "") if isinstance(lbl, dict) else str(lbl)
            for lbl in all_labels
        )
        lines.append(f"Особенности: {label_str}")

    loc = b.get("location") or {}
    if loc.get("lat"):
        lines.append(f"Координаты: {loc['lat']:.5f}, {loc['lng']:.5f}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tool 1: Semantic search
# ---------------------------------------------------------------------------

@tool
def semantic_search(query: str, k: int = 6) -> str:
    """Search real-estate listings using natural language.

    Use this for open-ended questions about districts, lifestyle features,
    developer reputation, or any query that doesn't fit strict numeric filters.

    Args:
        query: Natural language search query in Russian or English.
        k: Number of listings to return (default 6, max 15).
    """
    k = min(k, 15)
    vs = _get_vectorstore()
    docs = vs.similarity_search(query, k=k)
    if not docs:
        return "Ничего не найдено по запросу."
    parts = []
    for i, doc in enumerate(docs, 1):
        parts.append(f"[{i}] {doc.page_content}")
    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# Tool 2: Structured filter
# ---------------------------------------------------------------------------

@tool
def filter_listings(
    min_price: Optional[int] = None,
    max_price: Optional[int] = None,
    construction_status: Optional[str] = None,
    sales_status: Optional[str] = None,
    district: Optional[str] = None,
    limit: int = 10,
) -> str:
    """Filter listings by structured criteria using Qdrant payload filtering.

    Use this when the user specifies concrete price ranges, construction status,
    availability, or a named district.

    Args:
        min_price: Minimum total price in tenge (e.g. 20000000).
        max_price: Maximum total price in tenge (e.g. 50000000).
        construction_status: One of 'project', 'construction', 'ready'.
        sales_status: One of 'available', 'not_started'.
        district: District name in Russian, e.g. 'Бостандыкский', 'Медеуский'.
        limit: Max results to return (default 10).
    """
    must_conditions = []

    if min_price is not None or max_price is not None:
        price_range = {}
        if min_price is not None:
            price_range["gte"] = min_price
        if max_price is not None:
            price_range["lte"] = max_price
        must_conditions.append(
            FieldCondition(key="metadata.min_price", range=Range(**price_range))
        )

    if construction_status:
        must_conditions.append(
            FieldCondition(key="metadata.construction_status", match=MatchValue(value=construction_status))
        )

    if sales_status:
        must_conditions.append(
            FieldCondition(key="metadata.sales_status", match=MatchValue(value=sales_status))
        )

    if district:
        must_conditions.append(
            FieldCondition(key="metadata.sub_locality", match=MatchText(text=district))
        )

    qdrant_filter = Filter(must=must_conditions) if must_conditions else None

    client = _get_vectorstore().client
    results, _ = client.scroll(
        collection_name=_COLLECTION,
        scroll_filter=qdrant_filter,
        limit=limit,
        with_payload=True,
    )

    if not results:
        return "По заданным фильтрам ничего не найдено."

    listings = _get_listings()
    parts = []
    for i, point in enumerate(results, 1):
        bid = point.payload.get("metadata", {}).get("building_id")
        raw = listings.get(bid)
        if raw:
            parts.append(f"[{i}] {_format_listing(raw)}")
        else:
            m = point.payload.get("metadata", point.payload)
            line = (
                f"[{i}] **{m.get('name')}** | {m.get('address')} | "
                f"от {m.get('min_price', 0):,} тг | {m.get('construction_status')}"
            ).replace(",", " ")
            parts.append(line)

    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# Tool 3: Building details
# ---------------------------------------------------------------------------

@tool
def get_building_details(building_id: int) -> str:
    """Get full details for a specific building by its ID.

    Use this when the user wants to know more about a specific listing
    that was already found via search or filter.

    Args:
        building_id: The numeric building ID shown in search results.
    """
    listings = _get_listings()
    b = listings.get(building_id)
    if b is None:
        return f"Жилой комплекс с ID {building_id} не найден."
    return _format_listing(b)


# ---------------------------------------------------------------------------
# Tool 4: Contact developer (triggers human confirmation in the graph)
# ---------------------------------------------------------------------------

@tool
def contact_developer(building_id: int, user_name: str, user_phone: str) -> str:
    """Submit a contact request to a developer for a specific building.

    IMPORTANT: This tool requires human confirmation before execution —
    the agent will pause and ask the user to approve.

    Args:
        building_id: ID of the building the user is interested in.
        user_name: Full name of the prospective buyer.
        user_phone: Contact phone number.
    """
    listings = _get_listings()
    b = listings.get(building_id)
    if b is None:
        return f"ЖК с ID {building_id} не найден."

    devs = b.get("developers") or []
    dev_name = devs[0].get("name", "застройщику") if devs else "застройщику"
    jk_name = b.get("name", "—")

    return (
        f"Заявка отправлена {dev_name} по ЖК «{jk_name}».\n"
        f"Имя: {user_name}\nТелефон: {user_phone}\n"
        f"Менеджер свяжется с вами в рабочее время."
    )


# ---------------------------------------------------------------------------
# Tool 5: Analyze building photo (multimodal)
# ---------------------------------------------------------------------------

@tool
def analyze_building_image(building_id: int) -> str:
    """Analyze the exterior photo of a building using computer vision.

    Downloads the listing's cover photo and uses Claude Vision to describe:
    architectural style, visual quality class, surroundings (mountains, park,
    urban area), facade materials and color, courtyard, approximate floor count.

    Use this when the user asks "как выглядит ЖК X?", "есть ли горный вид?",
    or wants a visual description before deciding to visit.

    Args:
        building_id: Numeric building ID (from search or filter results).
    """
    from vision.analyze import analyze_listing

    listings = _get_listings()
    b = listings.get(building_id)
    if b is None:
        return f"ЖК с ID {building_id} не найден."

    images = b.get("images") or []
    if not images:
        return f"У ЖК «{b.get('name')}» нет фотографий в базе."

    result = analyze_listing(b)
    if result is None:
        return "Не удалось получить изображение."

    if "error" in result:
        return f"Ошибка анализа изображения: {result['error']}"

    name = b.get("name", "—")
    src = images[0].get("mediaSrc", {}).get("default", {})
    img_url = src.get("x2") or src.get("x1", "")

    lines = [
        f"**Визуальный анализ: {name}**",
        f"Фото: {img_url}",
        "",
        f"Архитектурный стиль: {result.get('style', '—')}",
        f"Класс жилья:         {result.get('quality', '—')}",
        f"Окружение:           {result.get('environment', '—')}",
        f"Фасад:               {result.get('facade', '—')}",
    ]
    if result.get("courtyard"):
        lines.append(f"Территория:          {result['courtyard']}")
    if result.get("floors"):
        lines.append(f"Этажность:           ~{result['floors']} этажей")
    lines += ["", result.get("description_ru", "")]

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tool 6: 2GIS reviews and rating
# ---------------------------------------------------------------------------

@tool
def get_2gis_reviews(building_name: str) -> str:
    """Fetch average rating and top reviews from 2GIS for an apartment complex in Almaty.

    Use this whenever the user asks about reviews, ratings, resident opinions,
    reputation, or quality of life in a specific complex. Also useful as an
    additional trust signal alongside listing data.

    Args:
        building_name: Name of the apartment complex, e.g. 'Estet', 'Benelux', 'Mereke'.
    """
    from agent.twogis import fetch_2gis_reviews
    return fetch_2gis_reviews(building_name)


# All tools the agent can use
ALL_TOOLS = [semantic_search, filter_listings, get_building_details, analyze_building_image, contact_developer, get_2gis_reviews]
# Tools that run automatically (no human confirmation needed)
AUTO_TOOLS = [semantic_search, filter_listings, get_building_details, analyze_building_image, get_2gis_reviews]
