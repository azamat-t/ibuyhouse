import requests
import re
import json
import time
import csv

BASE_URL = "https://korter.kz/новостройки-алматы"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


def extract_state(html: str) -> dict:
    """Extract and parse window.INITIAL_STATE JSON from page HTML."""
    idx = html.find("window.INITIAL_STATE")
    if idx == -1:
        raise ValueError("window.INITIAL_STATE not found in page")
    brace_start = html.index("{", idx)
    depth, in_str, escape = 0, False, False
    end = brace_start
    for i, ch in enumerate(html[brace_start:], brace_start):
        if escape:
            escape = False
            continue
        if ch == "\\" and in_str:
            escape = True
            continue
        if ch == '"' and not escape:
            in_str = not in_str
            continue
        if not in_str:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i
                    break
    return json.loads(html[brace_start : end + 1])


def flatten_building(b: dict) -> dict:
    """Flatten a building object to a simple dict for CSV output."""
    developer_names = ", ".join(d.get("name", "") for d in b.get("developers", []))
    developer_ids = ", ".join(
        str(d.get("developerId", "")) for d in b.get("developers", [])
    )

    images = b.get("images", [])
    image_urls = []
    for img in images:
        src = img.get("mediaSrc", {}).get("default", {})
        url = src.get("x1") or src.get("x2")
        if url:
            image_urls.append(url)

    feature_labels = ", ".join(
        lbl.get("label", "") if isinstance(lbl, dict) else str(lbl)
        for lbl in b.get("featureLabels", [])
    )
    labels = ", ".join(
        lbl.get("label", "") if isinstance(lbl, dict) else str(lbl)
        for lbl in b.get("labels", [])
    )

    loc = b.get("location") or {}
    main_geo = b.get("mainGeoObject") or {}

    return {
        "building_id": b.get("buildingId"),
        "name": b.get("name"),
        "url": "https://korter.kz" + b.get("url", ""),
        "address": b.get("address"),
        "sub_locality": b.get("subLocalityNominative"),
        "city": main_geo.get("name"),
        "min_price": b.get("minPrice"),
        "min_price_sqm": b.get("minPriceSqm"),
        "min_price_sqm_by_layouts": b.get("minPriceSqmByLayouts"),
        "status": b.get("status"),
        "sales_status": b.get("salesStatus"),
        "construction_status": b.get("constructionStatus"),
        "developer_names": developer_names,
        "developer_ids": developer_ids,
        "lat": loc.get("lat"),
        "lng": loc.get("lng"),
        "image_urls": "|".join(image_urls),
        "labels": labels,
        "feature_labels": feature_labels,
        "phone": b.get("phone"),
        "has_tax_inclusion": b.get("hasTaxInclusion"),
    }


def main():
    all_buildings: dict[int, dict] = {}

    for page in range(1, 14):
        url = BASE_URL if page == 1 else f"{BASE_URL}?page={page}"
        print(f"Fetching page {page}: {url}")
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()

        try:
            state = extract_state(resp.text)
        except (ValueError, json.JSONDecodeError) as e:
            print(f"  ERROR parsing page {page}: {e}")
            continue

        buildings = state.get("buildingListingStore", {}).get("buildings", [])
        new_count = 0
        for b in buildings:
            bid = b.get("buildingId")
            if bid not in all_buildings:
                all_buildings[bid] = b
                new_count += 1

        pagination = state.get("buildingListingStore", {}).get("pagination", {})
        total_pages = pagination.get("totalPages") if pagination else "?"
        print(f"  Found {len(buildings)} listings ({new_count} new) | total pages: {total_pages}")

        if page < 13:
            time.sleep(0.5)

    print(f"\nTotal unique buildings: {len(all_buildings)}")

    # Save raw JSON
    buildings_list = list(all_buildings.values())
    with open("korter_listings.json", "w", encoding="utf-8") as f:
        json.dump(buildings_list, f, ensure_ascii=False, indent=2)
    print("Saved korter_listings.json")

    # Save flattened CSV
    rows = [flatten_building(b) for b in buildings_list]
    if rows:
        with open("korter_listings.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        print("Saved korter_listings.csv")


if __name__ == "__main__":
    main()
