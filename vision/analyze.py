"""
Claude Vision analysis of real-estate building photos.

Given a JPEG image URL from korter.kz, downloads and sends it to
claude-sonnet-4-6 with a structured prompt.  Returns both a dict of
machine-readable attributes and a Russian prose description suitable for
appending to a RAG document — enabling queries like
"ЖК с горным видом", "современный фасад", "зелёный двор".
"""

import base64
import json
import re
from pathlib import Path

import requests
from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()

_client: Anthropic | None = None


def _get_client() -> Anthropic:
    global _client
    if _client is None:
        _client = Anthropic()
    return _client


ANALYSIS_PROMPT = """Ты анализируешь фотографию жилого комплекса в Алматы (Казахстан) для базы данных недвижимости.

Опиши здание по следующим критериям и верни ответ строго в формате JSON:

{
  "style": "<советский | советский реконструированный | современный | современный премиум | монолитный | таунхаус | загородный>",
  "quality": "<эконом | комфорт | комфорт+ | бизнес | премиум>",
  "environment": "<горы видны | лес/парк рядом | деловой центр | спальный район | пригород | вид на реку>",
  "facade": "<краткое описание материала и цвета фасада, 1 предложение>",
  "courtyard": "<описание двора/территории если видно, иначе null>",
  "floors": <примерное число этажей как целое число или null>,
  "description_ru": "<2–3 предложения на русском языке для поиска: архитектурный стиль, окружение, визуальный класс>"
}

Отвечай ТОЛЬКО валидным JSON, без пояснений."""


def fetch_image_b64(url: str, timeout: int = 15) -> tuple[str, str]:
    """Download image and return (base64_string, media_type)."""
    ua = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
    resp = requests.get(url, headers={"User-Agent": ua}, timeout=timeout)
    resp.raise_for_status()
    media_type = resp.headers.get("Content-Type", "image/jpeg").split(";")[0].strip()
    b64 = base64.standard_b64encode(resp.content).decode()
    return b64, media_type


def analyze_image_url(image_url: str) -> dict:
    """Analyze a building image URL with Claude Vision.

    Args:
        image_url: Public JPEG/PNG URL of the building photo.

    Returns:
        dict with keys: style, quality, environment, facade, courtyard,
        floors, description_ru — plus raw_url and error (if any).
    """
    try:
        b64, media_type = fetch_image_b64(image_url)
    except Exception as e:
        return {"error": f"Image fetch failed: {e}", "raw_url": image_url, "description_ru": ""}

    try:
        response = _get_client().messages.create(
            model="claude-sonnet-4-6",
            max_tokens=512,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": b64,
                            },
                        },
                        {"type": "text", "text": ANALYSIS_PROMPT},
                    ],
                }
            ],
        )
        text = response.content[0].text.strip()

        # Strip markdown fences if present
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)

        result = json.loads(text)
        result["raw_url"] = image_url
        return result

    except json.JSONDecodeError as e:
        return {
            "error": f"JSON parse error: {e}",
            "raw_url": image_url,
            "description_ru": text if "text" in dir() else "",
        }
    except Exception as e:
        return {"error": str(e), "raw_url": image_url, "description_ru": ""}


def analyze_listing(listing: dict) -> dict | None:
    """Analyze the first available image of a listing.

    Returns analysis dict (with building_id added) or None if no image.
    """
    images = listing.get("images") or []
    if not images:
        return None

    src = images[0].get("mediaSrc", {}).get("default", {})
    url = src.get("x2") or src.get("x1")
    if not url:
        return None

    result = analyze_image_url(url)
    result["building_id"] = listing.get("buildingId")
    result["building_name"] = listing.get("name", "")
    return result
