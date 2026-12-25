"""Generates high-retention YouTube Shorts scripts with a strong hook."""

from __future__ import annotations

import json
import logging
import os
import random
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

import requests

from src.trending import TrendCandidate, pick_best_trend

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
TOPICS_PATH = ROOT_DIR / "data" / "topics.json"
HISTORY_PATH = ROOT_DIR / "data" / "history.json"


@dataclass
class VideoScript:
    topic_id: str
    category: str
    title: str
    hook: str
    body: List[str]
    cta: str
    image_queries: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    source: str = "curated"

    @property
    def full_narration(self) -> str:
        parts = [self.hook, *self.body, self.cta]
        return " ".join(p.strip() for p in parts if p.strip())

    @property
    def description(self) -> str:
        hashtags = " ".join(f"#{t.lstrip('#')}" for t in self.tags[:8])
        return (
            f"{self.hook}\n\n"
            f"Daily space, history, and mind-blowing facts that keep you watching till the end.\n\n"
            f"{hashtags}"
        )


def _load_history() -> set[str]:
    if not HISTORY_PATH.exists():
        return set()
    try:
        data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
        return set(data.get("used_ids", []))
    except Exception:
        return set()


def save_used_id(topic_id: str) -> None:
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    used = _load_history()
    used.add(topic_id)
    HISTORY_PATH.write_text(
        json.dumps({"used_ids": sorted(used)}, indent=2) + "\n",
        encoding="utf-8",
    )


def _extract_json(text: str) -> Optional[dict]:
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def _generate_with_gemini(trend: Optional[TrendCandidate]) -> Optional[VideoScript]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    context = (
        f"Base the Short on this trending topic ({trend.source}):\n"
        f"Title: {trend.title}\nSummary: {trend.summary}\n"
        if trend
        else "Pick a fascinating, lesser-known true fact about space, astronomy, or shocking human history."
    )

    prompt = f"""You are a viral YouTube Shorts scriptwriter for a channel covering space, history, and mind-blowing facts.
{context}

Write a 35-to-45 second script (roughly 95-125 words total) designed for maximum watch-time retention.
Rules:
- Start with an irresistible 1-sentence HOOK in the first 2 seconds.
- Keep sentences short, vivid, dramatic, and easy to follow with voiceover.
- End with a punchy closing thought + short subscribe/follow CTA.
- Return ONLY valid JSON with these exact keys:
{{
  "title": "Catchy title under 75 chars",
  "category": "space" or "history",
  "hook": "Strong opening line",
  "body": ["sentence 1", "sentence 2", "sentence 3", "sentence 4"],
  "cta": "Closing line + short CTA",
  "image_queries": ["short visual query 1", "short visual query 2", "short visual query 3"],
  "tags": ["space", "history", "facts", "shorts"]
}}"""

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.9, "responseMimeType": "application/json"},
    }
    try:
        resp = requests.post(url, json=payload, timeout=30)
        resp.raise_for_status()
        raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        data = _extract_json(raw_text)
        if not data or not data.get("hook") or not data.get("body"):
            return None
        slug = re.sub(r"[^a-z0-9]+", "_", data["title"].lower()).strip("_")[:40]
        return VideoScript(
            topic_id=f"gemini_{slug}",
            category=data.get("category", "space"),
            title=data["title"][:95],
            hook=data["hook"],
            body=list(data["body"])[:6],
            cta=data.get("cta", "Follow for one mind-blowing fact every day."),
            image_queries=list(data.get("image_queries", []))[:4] or ["deep space nebula nasa"],
            tags=list(data.get("tags", ["space", "history", "facts", "shorts"]))[:10],
            source=trend.source if trend else "gemini_original",
        )
    except Exception as exc:
        logger.warning("Gemini script generation failed: %s", exc)
        return None


def _generate_from_trend_template(trend: TrendCandidate, used_ids: set[str]) -> Optional[VideoScript]:
    slug = re.sub(r"[^a-z0-9]+", "_", trend.title.lower()).strip("_")[:40]
    topic_id = f"trend_{slug}"
    if topic_id in used_ids:
        return None

    clean_summary = re.sub(r"\s+", " ", trend.summary).strip()
    if len(clean_summary) < 80:
        return None

    # Split summary into crisp voiceover sentences
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean_summary) if len(s.strip()) > 20]
    if len(sentences) < 2:
        return None

    if trend.category == "space":
        hook = "Stop scrolling. Space scientists just caught everyone's attention with this."
        queries = [trend.title[:45], "deep space galaxy nasa", "cosmos stars nebula nasa"]
        tags = ["space", "nasa", "trending", "universe", "sciencefacts", "shorts"]
    else:
        hook = "Most people have no idea this actually happened on this exact day in history."
        queries = [trend.title[:45], "historical painting archive", "ancient world architecture"]
        tags = ["history", "onthisday", "trending", "historyfacts", "storytime", "shorts"]

    return VideoScript(
        topic_id=topic_id,
        category=trend.category,
        title=trend.title[:90],
        hook=hook,
        body=sentences[:4],
        cta="Follow for daily space, history, and mind-blowing stories.",
        image_queries=queries,
        tags=tags,
        source=trend.source,
    )


def _pick_curated_topic(used_ids: set[str], category_hint: Optional[str] = None) -> VideoScript:
    topics = json.loads(TOPICS_PATH.read_text(encoding="utf-8"))
    available = [t for t in topics if t["id"] not in used_ids]
    if not available:
        # Reset cycle once all curated topics have been used
        logger.info("All curated topics used; cycling from the start.")
        available = topics

    if category_hint:
        matching = [t for t in available if t.get("category") == category_hint]
        if matching:
            available = matching

    chosen = random.choice(available)
    return VideoScript(
        topic_id=chosen["id"],
        category=chosen.get("category", "space"),
        title=chosen["title"],
        hook=chosen["hook"],
        body=list(chosen["body"]),
        cta=chosen["cta"],
        image_queries=list(chosen.get("image_queries", ["deep space nebula nasa"])),
        tags=list(chosen.get("tags", ["space", "history", "facts", "shorts"])),
        source="curated_bank",
    )


def generate_daily_script(prefer_trending: bool = True, prefer_geo: str = "US") -> VideoScript:
    """Create the best daily script: Gemini+Trend > Curated > Trend template."""
    used_ids = _load_history()
    trend = pick_best_trend(prefer_geo=prefer_geo) if prefer_trending else None

    # 1. If Gemini API key is configured, always prefer an AI-crafted viral script
    gemini_script = _generate_with_gemini(trend)
    if gemini_script and gemini_script.topic_id not in used_ids:
        logger.info("Generated script via Gemini (%s): %s", gemini_script.source, gemini_script.title)
        return gemini_script

    # 2. If there is a fresh Google Trend matching our niche, use it even without Gemini
    if trend and trend.source.startswith("google_trends"):
        trend_script = _generate_from_trend_template(trend, used_ids)
        if trend_script:
            logger.info("Generated script from Google Trend: %s", trend_script.title)
            return trend_script

    # 3. Prefer our punchy curated bank for maximum hook quality when running without an LLM key
    curated = _pick_curated_topic(used_ids, category_hint=None)
    logger.info("Selected curated high-retention script: %s", curated.title)
    return curated