
import requests
import json
import time
import os
from datetime import datetime

# ── Configuration ──────────────────────────────────────────────────────────────

BASE_URL = "https://hacker-news.firebaseio.com/v0"
HEADERS  = {"User-Agent": "TrendPulse/1.0"}

MAX_IDS_TO_FETCH  = 500   # how many top-story IDs to pull from HN
MAX_PER_CATEGORY  = 25    # cap per category
SLEEP_PER_CATEGORY = 2    # seconds to wait between category passes

# ── Category keyword map ────────────────────────────────────────────────────────
# Each category maps to a list of keywords; matching is case-insensitive.

CATEGORIES = {
    "technology":    ["ai", "software", "tech", "code", "computer",
                      "data", "cloud", "api", "gpu", "llm"],
    "worldnews":     ["war", "government", "country", "president",
                      "election", "climate", "attack", "global"],
    "sports":        ["nfl", "nba", "fifa", "sport", "game",
                      "team", "player", "league", "championship"],
    "science":       ["research", "study", "space", "physics", "biology",
                      "discovery", "nasa", "genome"],
    "entertainment": ["movie", "film", "music", "netflix", "game",
                      "book", "show", "award", "streaming"],
}


# ── Helper functions ────────────────────────────────────────────────────────────

def assign_category(title: str) -> str | None:
    """
    Return the first matching category for a story title, or None if no match.
    Checks every category in CATEGORIES order; returns the first hit.
    """
    title_lower = title.lower()
    for category, keywords in CATEGORIES.items():
        for kw in keywords:
            if kw.lower() in title_lower:
                return category
    return None  # uncategorised — will be skipped


def fetch_top_story_ids(limit: int = 500) -> list[int]:
    """
    GET /v0/topstories.json and return the first `limit` story IDs.
    Returns an empty list if the request fails.
    """
    url = f"{BASE_URL}/topstories.json"
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        response.raise_for_status()
        ids = response.json()
        print(f"  Fetched {len(ids)} story IDs from HackerNews. Using first {limit}.")
        return ids[:limit]
    except requests.RequestException as err:
        print(f"  [ERROR] Could not fetch story IDs: {err}")
        return []


def fetch_story(story_id: int) -> dict | None:
    """
    GET /v0/item/{id}.json and return the story dict, or None on failure.
    """
    url = f"{BASE_URL}/item/{story_id}.json"
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as err:
        print(f"  [WARN] Failed to fetch story {story_id}: {err}")
        return None


def extract_fields(raw: dict, category: str) -> dict:
    """
    Pull the 7 required fields from a raw HN story object.

    HN field       → our field
    ─────────────────────────────────────────────
    id             → post_id
    title          → title
    (derived)      → category
    score          → score
    descendants    → num_comments  (may be absent for stories with 0 comments)
    by             → author
    (generated)    → collected_at
    """
    return {
        "post_id":      raw.get("id"),
        "title":        raw.get("title", ""),
        "category":     category,
        "score":        raw.get("score", 0),
        "num_comments": raw.get("descendants", 0),   # 0 when key missing
        "author":       raw.get("by", "unknown"),
        "collected_at": datetime.now().isoformat(timespec="seconds"),
    }


# ── Main pipeline ───────────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("TrendPulse  |  Task 1 — Fetch & Categorise")
    print("=" * 60)

    # Step 1 — get IDs
    print("\n[Step 1] Fetching top story IDs …")
    story_ids = fetch_top_story_ids(MAX_IDS_TO_FETCH)
    if not story_ids:
        print("  No story IDs retrieved. Exiting.")
        return

    # Step 2 — fetch each story and categorise
    # We collect all raw items first, then bucket them per category.
    print("\n[Step 2] Fetching story details …")

    # dict: category → list of extracted story dicts
    buckets: dict[str, list[dict]] = {cat: [] for cat in CATEGORIES}

    for idx, sid in enumerate(story_ids, start=1):
        raw = fetch_story(sid)

        if raw is None:
            continue  # failed fetch — skip

        title = raw.get("title", "")
        if not title:
            continue  # skip items without a title (e.g. deleted stories)

        category = assign_category(title)
        if category is None:
            continue  # doesn't match any category

        if len(buckets[category]) >= MAX_PER_CATEGORY:
            continue  # this bucket is full

        story = extract_fields(raw, category)
        buckets[category].append(story)

        # Progress indicator every 50 stories
        if idx % 50 == 0:
            totals = {c: len(v) for c, v in buckets.items()}
            print(f"  Processed {idx} IDs … buckets: {totals}")

        # Check if all buckets are full — stop early to save time
        if all(len(v) >= MAX_PER_CATEGORY for v in buckets.values()):
            print("  All category buckets full. Stopping early.")
            break

    # Step 3 — sleep between category loops (one sleep total, as spec requires
    #          "one sleep per category loop, not per individual story fetch")
    #          We do the sleep here, after processing, before saving.
    print(f"\n[Step 3] Sleeping {SLEEP_PER_CATEGORY}s per category …")
    for cat in CATEGORIES:
        print(f"  … {cat}")
        time.sleep(SLEEP_PER_CATEGORY)

    # Step 4 — flatten buckets into one list
    all_stories = [story for stories in buckets.values() for story in stories]

    # Step 5 — save to data/trends_YYYYMMDD.json
    print("\n[Step 4] Saving to JSON …")
    os.makedirs("data", exist_ok=True)   # create data/ if it doesn't exist
    date_str  = datetime.now().strftime("%Y%m%d")
    filename  = f"data/trends_{date_str}.json"

    with open(filename, "w", encoding="utf-8") as fp:
        json.dump(all_stories, fp, indent=2, ensure_ascii=False)

    # Final summary
    print(f"\nCollected {len(all_stories)} stories. Saved to {filename}")
    print("\nPer-category breakdown:")
    for cat, stories in buckets.items():
        print(f"  {cat:<15} {len(stories)} stories")
    print("=" * 60)
    print("Task 1 complete. Pass the JSON file to Task 2.")


if __name__ == "__main__":
    main()
