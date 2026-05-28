"""
2GIS reviews and rating fetcher for Almaty buildings.

Uses the public 2GIS Catalog API (no key required for basic data) to get:
  - Building match by name
  - Average rating and review count
  - Top-5 review texts (requires TWOGIS_API_KEY; without it shows rating only)

Register a free key at https://dev.2gis.com/
Add to .env: TWOGIS_API_KEY=<your_key>
"""

import os
import requests

_CATALOG_URL = "https://catalog.api.2gis.com/3.0/items"
_REVIEWS_URL = "https://public-api.reviews.2gis.com/2.0/branches/{branch_id}/reviews"
_ALMATY_LOCATION = "76.889,43.238"
_PUBLIC_KEY = "demo"           # works for catalog search / rating only
_REVIEWS_KEY = os.getenv("TWOGIS_API_KEY", "")   # needed for review text


def fetch_2gis_reviews(building_name: str) -> str:
    """
    Search 2GIS Almaty for *building_name*, return formatted rating + reviews.

    Args:
        building_name: Name of the apartment complex (ЖК), e.g. 'Estet' or 'Benelux'.

    Returns:
        Formatted string with rating, review count, top-5 review texts (if key set),
        and a direct 2GIS link.
    """
    # ── 1. Search catalog ──────────────────────────────────────────────────────
    try:
        resp = requests.get(
            _CATALOG_URL,
            params={
                "q": building_name,
                "location": _ALMATY_LOCATION,
                "key": _PUBLIC_KEY,
                "fields": "items.reviews",
                "type": "building",
                "page_size": 5,
            },
            timeout=10,
        )
        resp.raise_for_status()
        items = resp.json().get("result", {}).get("items", [])
    except Exception as e:
        return f"[2GIS] Ошибка при поиске: {e}"

    if not items:
        return f"[2GIS] «{building_name}» не найдено в Алматы."

    item = items[0]
    branch_id = item.get("id", "").split("_")[0]   # numeric part
    found_name = item.get("name", building_name)
    reviews_meta = item.get("reviews") or {}
    rating = reviews_meta.get("general_rating")
    count = reviews_meta.get("general_review_count", 0)
    count_stars = reviews_meta.get("general_review_count_with_stars", count)
    url_2gis = f"https://2gis.kz/almaty/geo/{branch_id}"

    stars_str = ("★" * round(float(rating)) + "☆" * (5 - round(float(rating)))) if rating else "—"
    lines = [
        f"**2GIS: {found_name}**",
        f"Рейтинг: {stars_str} {rating or '—'}/5 · {count_stars} оценок, {count} отзывов с текстом",
        f"Ссылка: {url_2gis}",
        "",
    ]

    # ── 2. Fetch review texts (requires TWOGIS_API_KEY) ───────────────────────
    if _REVIEWS_KEY and branch_id:
        try:
            rev_resp = requests.get(
                _REVIEWS_URL.format(branch_id=branch_id),
                params={
                    "key": _REVIEWS_KEY,
                    "limit": 5,
                    "sort_by": "date_desc",
                },
                timeout=10,
            )
            reviews = rev_resp.json().get("reviews", []) if rev_resp.ok else []
        except Exception:
            reviews = []

        if reviews:
            lines.append("**Последние отзывы:**")
            for i, r in enumerate(reviews, 1):
                user = (r.get("user") or {}).get("name", "Аноним")
                r_stars = "★" * int(r.get("rating") or 0)
                date = (r.get("date_created") or "")[:10]
                text = (r.get("text") or "").strip()[:250]
                lines.append(f"[{i}] {r_stars} — {user} ({date})")
                if text:
                    lines.append(f"    {text}")
        else:
            lines.append(
                "_Текст отзывов недоступен без TWOGIS_API_KEY "
                "(получить бесплатно: https://dev.2gis.com/)_"
            )
    else:
        lines.append(
            "_Текст отзывов недоступен без TWOGIS_API_KEY "
            "(получить бесплатно: https://dev.2gis.com/)_"
        )

    return "\n".join(lines)
