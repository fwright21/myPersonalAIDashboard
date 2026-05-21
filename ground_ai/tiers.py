#!/usr/bin/env python3
"""Source ratings loader for Ground AI."""
import json
from pathlib import Path
from typing import Any, Dict, Optional

DATA_DIR = Path(__file__).parent / "data"
SOURCE_RATINGS_PATH = DATA_DIR / "source_ratings.json"


def load_source_ratings() -> Dict[str, Any]:
    """Load source ratings from JSON file."""
    if not SOURCE_RATINGS_PATH.exists():
        raise FileNotFoundError(f"Source ratings not found: {SOURCE_RATINGS_PATH}")
    with open(SOURCE_RATINGS_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {s["name"]: s for s in data["sources"]}


SOURCE_RATINGS: Dict[str, Any] = load_source_ratings()


def get_source_tier(source_name: str) -> Optional[Dict[str, Any]]:
    """Return full rating dict for source_name, or None if unknown."""
    return SOURCE_RATINGS.get(source_name)


def get_tier(source_name: str) -> Optional[int]:
    """Return tier number for source, or None if unknown."""
    source = get_source_tier(source_name)
    return source.get("tier") if source else None


def get_factuality(source_name: str) -> Optional[str]:
    """Return factuality rating for source, or None if unknown."""
    source = get_source_tier(source_name)
    return source.get("factuality_rating") if source else None


def get_hype_tendency(source_name: str) -> Optional[str]:
    """Return hype tendency for source, or None if unknown."""
    source = get_source_tier(source_name)
    return source.get("hype_tendency") if source else None


def auto_classify_unknown_source(source_name: str, sample_items: Optional[list] = None) -> Dict[str, Any]:
    """LLM-suggest tier for source not in JSON. Returns suggestion + flags for_human_review=True."""
    return {
        "name": source_name,
        "tier": 6,
        "factuality_rating": "medium",
        "hype_tendency": "medium",
        "for_human_review": True,
        "note": "Auto-classified: not in source_ratings.json"
    }


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        source = sys.argv[1]
        rating = get_source_tier(source)
        if rating:
            print(json.dumps(rating, indent=2))
        else:
            print(f"Source '{source}' not found. Run with source_name as argument.")
            sys.exit(1)
    else:
        print(f"Loaded {len(SOURCE_RATINGS)} sources from source_ratings.json")
        print("Usage: python tiers.py <source_name>")