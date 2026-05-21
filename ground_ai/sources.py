"""Source normalization helpers for Ground AI coverage items."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from ground_ai.tiers import SOURCE_RATINGS


@dataclass(frozen=True)
class NormalizedSource:
    source_key: str
    source_type: str
    alias: str
    confidence: float
    for_human_review: bool
    display_hint: str


REDDIT_MAP = {
    "localllama": "reddit_localllama",
    "machinelearning": "reddit_machinelearning",
    "artificial": "reddit_artificial",
    "singularity": "reddit_singularity",
}

DOMAIN_MAP = {
    "openai.com": ("openai_blog", "vendor"),
    "anthropic.com": ("anthropic_blog", "vendor"),
    "deepmind.google": ("deepmind_blog", "vendor"),
    "ai.meta.com": ("meta_ai_blog", "vendor"),
    "mistral.ai": ("mistral_blog", "vendor"),
    "arxiv.org": ("arxiv_cs_ai", "arxiv"),
    "huggingface.co": ("huggingface_blog", "blog"),
    "technologyreview.com": ("mit_tech_review", "journalism"),
    "theverge.com": ("the_verge_ai", "journalism"),
    "wired.com": ("wired_ai", "journalism"),
    "arstechnica.com": ("ars_technica_ai", "journalism"),
    "bloomberg.com": ("bloomberg_tech", "journalism"),
    "ft.com": ("financial_times_tech", "journalism"),
    "semafor.com": ("semafor_ai", "journalism"),
    "reuters.com": ("reuters_tech", "journalism"),
    "importai.substack.com": ("import_ai", "newsletter"),
    "oneusefulthing.org": ("one_useful_thing", "newsletter"),
    "latent.space": ("latent_space", "newsletter"),
    "stateofai.com": ("state_of_ai", "newsletter"),
    "stratechery.com": ("stratechery", "newsletter"),
    "newsletter.pragmaticengineer.com": ("pragmatic_engineer", "newsletter"),
    "aitidbits.ai": ("ai_tidbits", "newsletter"),
    "news.ycombinator.com": ("hacker_news", "hn"),
    "github.com": ("github_issues_trending", "github"),
    "youtube.com": ("youtube_ai_creators", "youtube"),
    "youtu.be": ("youtube_ai_creators", "youtube"),
}


def _domain(url: str | None) -> str:
    if not url:
        return ""
    try:
        host = urlparse(url).netloc.lower()
    except Exception:
        return ""
    if host.startswith("www."):
        host = host[4:]
    return host


def _domain_candidates(host: str) -> list[str]:
    if not host:
        return []
    parts = host.split(".")
    candidates = [host]
    for i in range(1, max(len(parts) - 1, 1)):
        candidates.append(".".join(parts[i:]))
    return candidates


def _unknown_key(source_type: str, alias: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", (alias or source_type or "source").lower()).strip("_")
    cleaned = cleaned[:32] or "source"
    suffix = hashlib.sha1((alias or source_type or "source").encode("utf-8")).hexdigest()[:8]
    return f"{source_type or 'source'}_unknown_{cleaned}_{suffix}"


def _reddit_source(url: str | None, source_type: str) -> NormalizedSource | None:
    if source_type != "reddit" and "reddit.com" not in (_domain(url) or ""):
        return None

    subreddit = ""
    if url:
        match = re.search(r"/r/([^/?#]+)", url, flags=re.IGNORECASE)
        if match:
            subreddit = match.group(1)

    if subreddit:
        key = REDDIT_MAP.get(subreddit.lower())
        if key:
            return NormalizedSource(key, "reddit", f"r/{subreddit}", 0.95, False, f"r/{subreddit}")
        alias = f"r/{subreddit}"
        return NormalizedSource(
            _unknown_key("reddit", alias),
            "reddit",
            alias,
            0.55,
            True,
            alias,
        )

    return NormalizedSource("reddit_artificial", "reddit", "reddit", 0.45, True, "Reddit")


def normalize_source(raw_item: dict[str, Any]) -> dict[str, Any]:
    """Normalize a raw/prediction source row to a source key used by Ground AI."""
    source_name = (raw_item.get("source_name") or "").strip()
    source_type = (raw_item.get("source_type") or "").strip().lower()
    url = raw_item.get("url") or ""

    if source_name and source_name in SOURCE_RATINGS:
        return NormalizedSource(
            source_name,
            source_type or "newsletter",
            source_name,
            1.0,
            False,
            SOURCE_RATINGS[source_name].get("display_name", source_name),
        ).__dict__

    if source_type == "hn":
        return NormalizedSource("hacker_news", "hn", "hn", 1.0, False, "Hacker News").__dict__

    reddit = _reddit_source(url, source_type)
    if reddit:
        return reddit.__dict__

    if source_type == "arxiv" or "arxiv.org" in _domain(url):
        return NormalizedSource("arxiv_cs_ai", "arxiv", "arxiv", 0.95, False, "arXiv").__dict__

    if source_type == "github":
        return NormalizedSource("github_issues_trending", "github", "github", 0.8, False, "GitHub").__dict__

    if source_type == "youtube":
        return NormalizedSource("youtube_ai_creators", "youtube", "youtube", 0.65, True, "YouTube").__dict__

    host = _domain(url)
    for candidate in _domain_candidates(host):
        if candidate in DOMAIN_MAP:
            key, mapped_type = DOMAIN_MAP[candidate]
            return NormalizedSource(
                key,
                mapped_type,
                candidate,
                0.9,
                key not in SOURCE_RATINGS,
                SOURCE_RATINGS.get(key, {}).get("display_name", candidate),
            ).__dict__

    alias = host or source_name or source_type or "unknown"
    inferred_type = source_type or "web"
    if source_name and source_name not in SOURCE_RATINGS:
        alias = source_name
        inferred_type = source_type or "newsletter"

    key = _unknown_key(inferred_type, alias)
    return NormalizedSource(
        key,
        inferred_type,
        alias,
        0.35,
        True,
        alias,
    ).__dict__
