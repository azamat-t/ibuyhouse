"""
Korter MCP Server — real-estate listings for Almaty from korter.kz

Exposes three tools to any MCP client (Claude Desktop, agent frameworks, etc.):

  search_listings   — semantic search over 242 listings via Qdrant embeddings
  filter_listings   — structured filter: price range, construction status, district
  get_market_stats  — aggregate statistics: counts, price distribution, district breakdown

Transport: stdio (standard for local MCP servers)

Run directly:
    python mcp_server/server.py

Register in Claude Desktop (~/.config/claude/claude_desktop_config.json):
    {
      "mcpServers": {
        "korter": {
          "command": "python3",
          "args": ["/Users/azamat/Desktop/LLM/Final_project/mcp_server/server.py"]
        }
      }
    }
"""

import json
import os
import statistics
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv(Path(__file__).parent.parent / ".env")

# ---------------------------------------------------------------------------
# Data layer — loaded once at startup
# ---------------------------------------------------------------------------

_ROOT = Path(__file__).parent.parent

# Lazily import Qdrant only when first tool is called so the server starts fast
_vectorstore = None
_qdrant_client = None
_listings_by_id: dict = {}


def _load_data():
    global _vectorstore, _qdrant_client, _listings_by_id

    listings_path = _ROOT / "korter_listings.json"
    with open(listings_path, encoding="utf-8") as f:
        data = json.load(f)
    _listings_by_id = {item["buildingId"]: item for item in data}

    from langchain_openai import OpenAIEmbeddings
    from langchain_qdrant import QdrantVectorStore
    from qdrant_client import QdrantClient

    _qdrant_client = QdrantClient(path=str(_ROOT / "qdrant_db"))
    _vectorstore = QdrantVectorStore(
        client=_qdrant_client,
        collection_name="korter_almaty",
        embedding=OpenAIEmbeddings(model="text-embedding-3-small"),
    )


def _ensure_loaded():
    if _vectorstore is None:
        _load_data()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_CONSTRUCTION_RU = {
    "project": "проект",
    "construction": "строится",
    "ready": "сдан",
}
_SALES_RU = {
    "available": "в продаже",
    "not_started": "продажи не начаты",
}


def _fmt(b: dict) -> str:
    name = b.get("name", "—")
    address = b.get("address", "—")
    city = (b.get("mainGeoObject") or {}).get("name", "Алматы")
    sub = b.get("subLocalityNominative") or ""
    location = f"{sub}, {city}" if sub else city

    devs = b.get("developers") or []
    dev = ", ".join(d.get("name", "") for d in devs) if devs else "не указан"

    min_price = b.get("minPrice")
    min_sqm = b.get("minPriceSqm")
    price = f"{min_price:,} тг".replace(",", " ") if min_price else "не указана"
    sqm = f"{min_sqm:,} тг/м²".replace(",", " ") if min_sqm else "не указана"

    c_status = _CONSTRUCTION_RU.get(b.get("constructionStatus"), b.get("constructionStatus") or "—")
    s_status = _SALES_RU.get(b.get("salesStatus"), b.get("salesStatus") or "—")
    url = "https://korter.kz" + b.get("url", "")

    return (
        f"**{name}** (ID: {b.get('buildingId')})\n"
        f"  Адрес: {address}, {location}\n"
        f"  Застройщик: {dev}\n"
        f"  Цена от: {price} | {sqm}\n"
        f"  Статус: {c_status} | {s_status}\n"
        f"  Ссылка: {url}"
    )


# ---------------------------------------------------------------------------
# MCP server
# ---------------------------------------------------------------------------

mcp = FastMCP(
    name="korter-almaty",
    instructions=(
        "Сервер с данными о новостройках Алматы (korter.kz). "
        "Используй search_listings для свободного поиска, "
        "filter_listings для точных фильтров по цене / статусу / району, "
        "get_market_stats для аналитики рынка."
    ),
)


@mcp.tool()
def search_listings(query: str, k: int = 6) -> str:
    """Семантический поиск по жилым комплексам Алматы.

    Используй для открытых запросов: «тихий район», «рядом с парком»,
    «застройщик Bazis», «панорамный вид», «эко-жильё» и т.п.

    Args:
        query: Поисковый запрос на русском или английском.
        k: Число результатов (1–15, по умолчанию 6).

    Returns:
        Список найденных ЖК с адресами, ценами и ссылками.
    """
    _ensure_loaded()
    k = max(1, min(k, 15))
    docs = _vectorstore.similarity_search(query, k=k)
    if not docs:
        return "По запросу ничего не найдено."

    lines = [f"Найдено {len(docs)} объект(ов) по запросу «{query}»:\n"]
    for i, doc in enumerate(docs, 1):
        bid = doc.metadata.get("building_id")
        raw = _listings_by_id.get(bid)
        lines.append(f"[{i}] {_fmt(raw) if raw else doc.page_content}")
    return "\n\n".join(lines)


@mcp.tool()
def filter_listings(
    min_price: Optional[int] = None,
    max_price: Optional[int] = None,
    construction_status: Optional[str] = None,
    sales_status: Optional[str] = None,
    district: Optional[str] = None,
    limit: int = 10,
) -> str:
    """Фильтрация новостроек по структурированным критериям.

    Используй, когда пользователь указывает конкретные параметры:
    ценовой диапазон, статус строительства, район или доступность.

    Args:
        min_price: Минимальная цена в тенге (напр. 20000000).
        max_price: Максимальная цена в тенге (напр. 50000000).
        construction_status: «project» / «construction» / «ready».
        sales_status: «available» / «not_started».
        district: Район на русском: «Бостандыкский», «Медеуский»,
                  «Алмалинский», «Ауэзовский», «Турксибский»,
                  «Алатауский», «Наурызбайский», «Жетысуский».
        limit: Максимальное число результатов (по умолчанию 10).

    Returns:
        Отфильтрованный список ЖК.
    """
    _ensure_loaded()

    from qdrant_client.models import FieldCondition, Filter, MatchText, MatchValue, Range

    must = []
    if min_price is not None or max_price is not None:
        rng = {}
        if min_price is not None:
            rng["gte"] = min_price
        if max_price is not None:
            rng["lte"] = max_price
        must.append(FieldCondition(key="metadata.min_price", range=Range(**rng)))

    if construction_status:
        must.append(FieldCondition(key="metadata.construction_status", match=MatchValue(value=construction_status)))

    if sales_status:
        must.append(FieldCondition(key="metadata.sales_status", match=MatchValue(value=sales_status)))

    if district:
        must.append(FieldCondition(key="metadata.sub_locality", match=MatchText(text=district)))

    results, _ = _qdrant_client.scroll(
        collection_name="korter_almaty",
        scroll_filter=Filter(must=must) if must else None,
        limit=limit,
        with_payload=True,
    )

    if not results:
        return "По заданным фильтрам ничего не найдено."

    applied = []
    if min_price:
        applied.append(f"цена от {min_price:,} тг".replace(",", " "))
    if max_price:
        applied.append(f"до {max_price:,} тг".replace(",", " "))
    if construction_status:
        applied.append(_CONSTRUCTION_RU.get(construction_status, construction_status))
    if sales_status:
        applied.append(_SALES_RU.get(sales_status, sales_status))
    if district:
        applied.append(district)

    header = f"Найдено {len(results)} объект(ов)"
    if applied:
        header += " [" + ", ".join(applied) + "]"
    header += ":\n"

    lines = [header]
    for i, point in enumerate(results, 1):
        bid = point.payload.get("metadata", {}).get("building_id")
        raw = _listings_by_id.get(bid)
        lines.append(f"[{i}] {_fmt(raw) if raw else str(point.payload)}")

    return "\n\n".join(lines)


@mcp.tool()
def get_market_stats(group_by: str = "all") -> str:
    """Агрегированная статистика рынка новостроек Алматы.

    Даёт общую картину: сколько объектов, диапазоны цен, распределение
    по статусам строительства и районам.

    Args:
        group_by: Разрез анализа:
            «all»      — общая сводка (по умолчанию)
            «status»   — разбивка по статусу строительства
            «district» — разбивка по районам
            «price»    — ценовые диапазоны и перцентили

    Returns:
        Форматированный текстовый отчёт.
    """
    _ensure_loaded()
    listings = list(_listings_by_id.values())

    if group_by == "status":
        return _stats_by_status(listings)
    if group_by == "district":
        return _stats_by_district(listings)
    if group_by == "price":
        return _stats_price(listings)
    return _stats_all(listings)


def _stats_all(listings: list) -> str:
    total = len(listings)
    with_price = [l for l in listings if l.get("minPrice")]
    prices = sorted(l["minPrice"] for l in with_price)

    by_status = {}
    for l in listings:
        s = _CONSTRUCTION_RU.get(l.get("constructionStatus"), "неизвестно")
        by_status[s] = by_status.get(s, 0) + 1

    by_sales = {}
    for l in listings:
        s = _SALES_RU.get(l.get("salesStatus"), "неизвестно")
        by_sales[s] = by_sales.get(s, 0) + 1

    lines = [
        f"## Рынок новостроек Алматы — сводка\n",
        f"Всего объектов: **{total}**",
        f"Объектов с ценой: {len(with_price)} ({len(with_price)*100//total}%)\n",
        "### По статусу строительства",
    ]
    for status, count in sorted(by_status.items(), key=lambda x: -x[1]):
        lines.append(f"  • {status}: {count}")

    lines.append("\n### По статусу продаж")
    for status, count in sorted(by_sales.items(), key=lambda x: -x[1]):
        lines.append(f"  • {status}: {count}")

    if prices:
        lines += [
            "\n### Цены",
            f"  • Минимальная: {prices[0]:,} тг".replace(",", " "),
            f"  • Максимальная: {prices[-1]:,} тг".replace(",", " "),
            f"  • Медиана: {int(statistics.median(prices)):,} тг".replace(",", " "),
        ]

    return "\n".join(lines)


def _stats_by_status(listings: list) -> str:
    groups: dict[str, list] = {}
    for l in listings:
        key = _CONSTRUCTION_RU.get(l.get("constructionStatus"), "неизвестно")
        groups.setdefault(key, []).append(l)

    lines = ["## Разбивка по статусу строительства\n"]
    for status, items in sorted(groups.items(), key=lambda x: -len(x[1])):
        prices = [i["minPrice"] for i in items if i.get("minPrice")]
        lines.append(f"### {status.capitalize()} — {len(items)} объект(ов)")
        if prices:
            lines.append(f"  Цены: {min(prices):,} – {max(prices):,} тг | медиана {int(statistics.median(prices)):,} тг".replace(",", " "))
        lines.append("")
    return "\n".join(lines)


def _stats_by_district(listings: list) -> str:
    groups: dict[str, list] = {}
    for l in listings:
        key = l.get("subLocalityNominative") or "другое / пригород"
        groups.setdefault(key, []).append(l)

    lines = ["## Разбивка по районам Алматы\n"]
    for district, items in sorted(groups.items(), key=lambda x: -len(x[1])):
        prices = [i["minPrice"] for i in items if i.get("minPrice")]
        ready = sum(1 for i in items if i.get("constructionStatus") == "ready")
        lines.append(f"**{district}** — {len(items)} ЖК ({ready} сдано)")
        if prices:
            lines.append(f"  Цены: {min(prices):,} – {max(prices):,} тг".replace(",", " "))
    return "\n".join(lines)


def _stats_price(listings: list) -> str:
    prices = sorted(l["minPrice"] for l in listings if l.get("minPrice"))
    if not prices:
        return "Нет данных по ценам."

    n = len(prices)
    brackets = [
        ("до 20 млн",        0,          20_000_000),
        ("20–40 млн",   20_000_001,      40_000_000),
        ("40–80 млн",   40_000_001,      80_000_000),
        ("80–150 млн",  80_000_001,     150_000_000),
        ("150 млн+",   150_000_001, 9_999_999_999),
    ]

    lines = [f"## Ценовое распределение ({n} объектов с ценой)\n"]
    for label, lo, hi in brackets:
        count = sum(1 for p in prices if lo <= p <= hi)
        bar = "█" * (count * 20 // n) if n else ""
        lines.append(f"  {label:12s}  {bar} {count}")

    p = lambda pct: prices[int(pct / 100 * n)]
    lines += [
        "",
        f"Минимум:   {prices[0]:>15,} тг".replace(",", " "),
        f"25-й перц: {p(25):>15,} тг".replace(",", " "),
        f"Медиана:   {int(statistics.median(prices)):>15,} тг".replace(",", " "),
        f"75-й перц: {p(75):>15,} тг".replace(",", " "),
        f"Максимум:  {prices[-1]:>15,} тг".replace(",", " "),
    ]
    return "\n".join(lines)


@mcp.tool()
def get_2gis_reviews(building_name: str) -> str:
    """Рейтинг и отзывы с 2GIS для жилого комплекса в Алматы.

    Возвращает средний рейтинг, количество оценок и (при наличии TWOGIS_API_KEY)
    топ-5 текстовых отзывов жителей.

    Args:
        building_name: Название ЖК, например «Estet», «Benelux», «Mereke».

    Returns:
        Форматированная строка с рейтингом, количеством отзывов и их текстом.
    """
    import sys
    sys.path.insert(0, str(_ROOT))
    from agent.twogis import fetch_2gis_reviews
    return fetch_2gis_reviews(building_name)


if __name__ == "__main__":
    mcp.run(transport="stdio")
