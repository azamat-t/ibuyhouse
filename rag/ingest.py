"""
Ingest korter_listings.json into a persistent Qdrant collection.

Chunking strategy: one Document per listing.
Each listing is ~100-150 tokens, so no further splitting is needed —
listings are atomic semantic units. Splitting them would break coherence.

Embedding model: text-embedding-3-small (OpenAI)
- 1536-dim, strong multilingual performance, low cost (~$0.02 / 1M tokens)
- Adequate for Russian-language real estate queries

Vector DB: Qdrant with local disk persistence (./qdrant_db)
- Supports payload filtering by price, status, coordinates — useful for
  structured queries like "cheap apartments under construction"
"""

import json
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

load_dotenv()

LISTINGS_PATH = Path(__file__).parent.parent / "korter_listings.json"
VISION_PATH = Path(__file__).parent.parent / "vision_descriptions.json"
QDRANT_PATH = Path(__file__).parent.parent / "qdrant_db"
COLLECTION_NAME = "korter_almaty"

CONSTRUCTION_STATUS_RU = {
    "project": "проект",
    "construction": "строится",
    "ready": "сдан",
    None: "неизвестно",
}

SALES_STATUS_RU = {
    "available": "в продаже",
    "not_started": "продажи не начаты",
    None: "неизвестно",
}


def _load_vision_descriptions() -> dict:
    """Load vision_descriptions.json if present, return {building_id: description_ru}."""
    if not VISION_PATH.exists():
        return {}
    with open(VISION_PATH, encoding="utf-8") as f:
        raw = json.load(f)
    return {
        int(k): v.get("description_ru", "")
        for k, v in raw.items()
        if v.get("description_ru") and not v.get("error")
    }


def listing_to_document(listing: dict, vision_desc: str = "") -> Document:
    """Convert a raw listing dict to a LangChain Document.

    The page_content is a natural-language description in Russian designed
    for semantic similarity search. Metadata carries structured fields for
    Qdrant payload filtering.
    """
    name = listing.get("name", "—")
    address = listing.get("address", "—")
    city = (listing.get("mainGeoObject") or {}).get("name", "Алматы")
    sub_locality = listing.get("subLocalityNominative") or ""
    location_str = f"{sub_locality}, {city}" if sub_locality else city

    developers = listing.get("developers") or []
    developer_names = (
        ", ".join(d.get("name", "") for d in developers) if developers else "не указан"
    )

    min_price = listing.get("minPrice")
    min_price_sqm = listing.get("minPriceSqm")
    price_str = f"{min_price:,} тг".replace(",", " ") if min_price else "не указана"
    sqm_str = (
        f"{min_price_sqm:,} тг/м²".replace(",", " ") if min_price_sqm else "не указана"
    )

    construction_status = CONSTRUCTION_STATUS_RU.get(
        listing.get("constructionStatus"), listing.get("constructionStatus") or "—"
    )
    sales_status = SALES_STATUS_RU.get(
        listing.get("salesStatus"), listing.get("salesStatus") or "—"
    )

    feature_labels = listing.get("featureLabels") or []
    labels = listing.get("labels") or []
    all_labels = feature_labels + labels
    labels_str = (
        ", ".join(
            lbl.get("label", "") if isinstance(lbl, dict) else str(lbl)
            for lbl in all_labels
        )
        if all_labels
        else ""
    )

    url = "https://korter.kz" + listing.get("url", "")
    loc = listing.get("location") or {}

    content_parts = [
        f"Жилой комплекс: {name}",
        f"Адрес: {address}, {location_str}",
        f"Застройщик: {developer_names}",
        f"Минимальная цена: от {price_str}",
        f"Цена за м²: от {sqm_str}",
        f"Статус строительства: {construction_status}",
        f"Статус продаж: {sales_status}",
    ]
    if labels_str:
        content_parts.append(f"Особенности: {labels_str}")
    if vision_desc:
        content_parts.append(f"Визуальное описание: {vision_desc}")
    content_parts.append(f"Ссылка: {url}")

    page_content = "\n".join(content_parts)

    metadata = {
        "building_id": listing.get("buildingId"),
        "name": name,
        "address": address,
        "city": city,
        "sub_locality": sub_locality,
        "developer_names": developer_names,
        "min_price": min_price or 0,
        "min_price_sqm": min_price_sqm or 0,
        "construction_status": listing.get("constructionStatus") or "",
        "sales_status": listing.get("salesStatus") or "",
        "lat": loc.get("lat"),
        "lng": loc.get("lng"),
        "url": url,
    }

    return Document(page_content=page_content, metadata=metadata)


def ingest(force: bool = False) -> QdrantVectorStore:
    """Load listings, embed them, and persist to Qdrant.

    If the collection already exists and force=False, skips re-ingestion
    and returns the existing store.
    """
    embeddings = OpenAIEmbeddings(model="text-embedding-3-small")

    client = QdrantClient(path=str(QDRANT_PATH))

    existing = [c.name for c in client.get_collections().collections]
    if COLLECTION_NAME in existing and not force:
        print(f"Collection '{COLLECTION_NAME}' already exists — skipping ingestion.")
        return QdrantVectorStore(
            client=client,
            collection_name=COLLECTION_NAME,
            embedding=embeddings,
        )

    # (Re)create collection
    if COLLECTION_NAME in existing:
        client.delete_collection(COLLECTION_NAME)

    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(size=1536, distance=Distance.COSINE),
    )

    with open(LISTINGS_PATH, encoding="utf-8") as f:
        listings = json.load(f)

    vision = _load_vision_descriptions()
    if vision:
        print(f"Loaded visual descriptions for {len(vision)} buildings.")

    docs = [
        listing_to_document(listing, vision_desc=vision.get(listing.get("buildingId"), ""))
        for listing in listings
    ]
    print(f"Created {len(docs)} documents from {len(listings)} listings ({len(vision)} with vision).")

    store = QdrantVectorStore(
        client=client,
        collection_name=COLLECTION_NAME,
        embedding=embeddings,
    )
    store.add_documents(docs)
    print(f"Ingested {len(docs)} documents into Qdrant collection '{COLLECTION_NAME}'.")

    return store


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Ingest korter listings into Qdrant")
    parser.add_argument("--force", action="store_true", help="Re-embed even if collection exists")
    args = parser.parse_args()

    ingest(force=args.force)
    print("Done.")
