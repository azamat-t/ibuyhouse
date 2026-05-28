"""
Batch-analyze building images and re-ingest Qdrant with visual descriptions.

Two-phase process:
  Phase 1 — Image analysis:
    Downloads and analyzes photos via Claude Vision.
    Saves results to vision_descriptions.json.
    This is intentionally separate so you can re-run ingestion without
    re-paying for vision API calls.

  Phase 2 — Re-ingestion:
    rag/ingest.py reads vision_descriptions.json (if present) and appends
    the visual description to each listing's page_content before embedding.
    Triggers rebuild of the Qdrant collection.

Usage:
    # Analyze 30 buildings then re-ingest
    python -m vision.enrich

    # Analyze all 242 buildings (takes ~15 min, costs ~$0.50)
    python -m vision.enrich --all

    # Only re-ingest using existing vision_descriptions.json
    python -m vision.enrich --ingest-only

    # Only run vision analysis, skip ingestion
    python -m vision.enrich --analyze-only --limit 50
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

_ROOT = Path(__file__).parent.parent
VISION_FILE = _ROOT / "vision_descriptions.json"
LISTINGS_FILE = _ROOT / "korter_listings.json"

DEFAULT_LIMIT = 30  # number of buildings to analyze in the default run


def load_existing() -> dict[int, dict]:
    """Load previously saved vision descriptions."""
    if VISION_FILE.exists():
        with open(VISION_FILE, encoding="utf-8") as f:
            raw = json.load(f)
        return {int(k): v for k, v in raw.items()}
    return {}


def save(descriptions: dict[int, dict]) -> None:
    with open(VISION_FILE, "w", encoding="utf-8") as f:
        json.dump(descriptions, f, ensure_ascii=False, indent=2)


def run_analysis(limit: int | None = DEFAULT_LIMIT) -> dict[int, dict]:
    """Analyze building images and return {building_id: analysis_dict}."""
    from vision.analyze import analyze_listing

    with open(LISTINGS_FILE, encoding="utf-8") as f:
        listings = json.load(f)

    existing = load_existing()
    to_process = [l for l in listings if l["buildingId"] not in existing]
    if limit:
        to_process = to_process[:limit]

    print(f"Already analyzed: {len(existing)}")
    print(f"Will analyze:     {len(to_process)}")

    results = dict(existing)
    errors = 0

    for i, listing in enumerate(to_process, 1):
        bid = listing["buildingId"]
        name = listing.get("name", "?")
        print(f"  [{i}/{len(to_process)}] {name} (ID {bid})... ", end="", flush=True)

        analysis = analyze_listing(listing)
        if analysis is None:
            print("no image")
            continue

        if "error" in analysis:
            print(f"ERROR: {analysis['error']}")
            errors += 1
        else:
            desc = analysis.get("description_ru", "")
            print(f"ok — {desc[:60]}...")

        results[bid] = analysis
        save(results)  # incremental save

        time.sleep(0.3)  # polite rate limit

    print(f"\nAnalysis complete: {len(results)} total, {errors} errors.")
    return results


def run_ingestion() -> None:
    """Re-run rag/ingest.py --force to rebuild Qdrant with visual context."""
    print("\nRe-ingesting into Qdrant with visual descriptions...")
    result = subprocess.run(
        [sys.executable, "-m", "rag.ingest", "--force"],
        cwd=str(_ROOT),
        capture_output=False,
    )
    if result.returncode != 0:
        print("Ingestion failed.")
        sys.exit(1)
    print("Re-ingestion complete.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true", help=f"Analyze all 242 buildings (default: {DEFAULT_LIMIT})")
    parser.add_argument("--limit", type=int, default=None, help="Max buildings to analyze")
    parser.add_argument("--analyze-only", action="store_true", help="Skip ingestion step")
    parser.add_argument("--ingest-only", action="store_true", help="Skip analysis, just re-ingest")
    args = parser.parse_args()

    if not args.ingest_only:
        limit = None if args.all else (args.limit or DEFAULT_LIMIT)
        run_analysis(limit=limit)

    if not args.analyze_only:
        run_ingestion()


if __name__ == "__main__":
    main()
