"""Discovers trending space, history, and curiosity topics from public feeds."""

from __future__ import annotations

import datetime as dt
import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import List, Optional

import requests

logger = logging.getLogger(__name__)

HEADERS = {"User-Agent": "YouTubeShortsBot/1.0 (+https://github.com)"}

NICHE_KEYWORDS = {
    "space", "nasa", "planet", "star", "galaxy", "black hole", "moon", "mars",
    "asteroid", "comet", "eclipse", "rocket", "webb", "telescope", "alien",
    "universe", "solar", "orbit", "earth", "astronaut", "spacex", "jupiter",
    "saturn", "history", "ancient", "empire", "pyramid", "roman", "discovery",
    "archaeolog", "fossil", "dinosaur", "century", "war", "king", "queen",
    "scientist", "mystery", "ocean", "volcano", "time", "brain", "human",
}


@dataclass
class TrendCandidate:
    source: str
    title: str
    summary: str
    category: str = "space"
    url: str = ""


def _clean_text(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


EXCLUDED_TERMS = ("star wars", "star trek", "wars remake", "movie", "trailer", "game remake", "netflix")


def _matches_niche(text: str) -> bool:
    lower = text.lower()
    if any(term in lower for term in EXCLUDED_TERMS):
        return False
    return any(re.search(rf"\b{re.escape(kw)}", lower) for kw in NICHE_KEYWORDS)


def fetch_nasa_news(limit: int = 5) -> List[TrendCandidate]:
    """Fetch latest space breaking news from NASA RSS."""
    url = "https://www.nasa.gov/news-release/feed/"
    results: List[TrendCandidate] = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        for item in root.findall(".//item")[:limit]:
            title = _clean_text(item.findtext("title", ""))
            desc = _clean_text(item.findtext("description", ""))
            link = _clean_text(item.findtext("link", ""))
            if title:
                results.append(
                    TrendCandidate(
                        source="nasa_news",
                        title=title,
                        summary=desc[:350],
                        category="space",
                        url=link,
                    )
                )
    except Exception as exc:
        logger.warning("Failed to fetch NASA RSS: %s", exc)
    return results


def fetch_google_trends_matching_niche(geo: str = "US", limit: int = 10) -> List[TrendCandidate]:
    """Fetch Google Trends daily RSS and keep items relevant to space/history/science."""
    url = f"https://trends.google.com/trending/rss?geo={geo}"
    results: List[TrendCandidate] = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        for item in root.findall(".//item")[:limit]:
            title = _clean_text(item.findtext("title", ""))
            desc = _clean_text(item.findtext("description", ""))
            combined = f"{title} {desc}"
            if title and _matches_niche(combined):
                category = "history" if any(w in combined.lower() for w in ("history", "ancient", "war", "king", "roman", "pyramid")) else "space"
                results.append(
                    TrendCandidate(
                        source=f"google_trends_{geo.lower()}",
                        title=title,
                        summary=desc[:300] or f"Trending topic today: {title}",
                        category=category,
                    )
                )
    except Exception as exc:
        logger.warning("Failed to fetch Google Trends RSS (%s): %s", geo, exc)
    return results


def fetch_wikipedia_on_this_day(limit: int = 5) -> List[TrendCandidate]:
    """Fetch notable historical events that happened on today's date."""
    today = dt.datetime.now(dt.timezone.utc)
    url = f"https://api.wikimedia.org/feed/v1/wikipedia/en/onthisday/selected/{today.month:02d}/{today.day:02d}"
    results: List[TrendCandidate] = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        events = data.get("selected", [])
        events_sorted = sorted(
            events,
            key=lambda e: (1 if _matches_niche(e.get("text", "")) else 0, len(e.get("pages", []))),
            reverse=True,
        )
        for event in events_sorted[:limit]:
            year = event.get("year", "")
            text = _clean_text(event.get("text", ""))
            if not text:
                continue
            pages = event.get("pages", [])
            extract = _clean_text(pages[0].get("extract", "")) if pages else ""
            title = f"On This Day in {year}: {text[:90]}"
            results.append(
                TrendCandidate(
                    source="wikipedia_on_this_day",
                    title=title,
                    summary=f"{text} {extract[:350]}".strip(),
                    category="history",
                )
            )
    except Exception as exc:
        logger.warning("Failed to fetch Wikipedia On This Day: %s", exc)
    return results


def pick_best_trend(prefer_geo: str = "US") -> Optional[TrendCandidate]:
    """Return the highest-priority trending candidate for today, if available."""
    google_trends = fetch_google_trends_matching_niche(geo=prefer_geo)
    if google_trends:
        logger.info("Found matching Google Trend: %s", google_trends[0].title)
        return google_trends[0]

    nasa = fetch_nasa_news(limit=3)
    if nasa:
        logger.info("Using NASA breaking news candidate: %s", nasa[0].title)
        return nasa[0]

    wiki = fetch_wikipedia_on_this_day(limit=3)
    if wiki:
        logger.info("Using Wikipedia On This Day candidate: %s", wiki[0].title)
        return wiki[0]

    return None