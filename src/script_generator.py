
"""Generate engaging fictional animated stories for YouTube Shorts."""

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

from src.trending import pick_best_trend

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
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
    source: str = "animated_story"
    scene_visuals: List[str] = field(default_factory=list)

    @property
    def full_narration(self) -> str:
        return " ".join(
            p.strip()
            for p in [self.hook, *self.body, self.cta]
            if p and p.strip()
        )

    @property
    def description(self) -> str:
        hashtags = " ".join(
            f"#{tag.lstrip('#')}" for tag in self.tags[:8]
        )
        return (
            f"{self.hook}\n\n"
            "Original animated stories. New episodes every day.\n\n"
            f"{hashtags}"
        )


def _load_history() -> set[str]:
    if not HISTORY_PATH.exists():
        return set()

    try:
        data = json.loads(
            HISTORY_PATH.read_text(encoding="utf-8")
        )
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


def _generate_with_gemini() -> Optional[VideoScript]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        return None

    prompt = """
You are an expert writer of viral fictional animated YouTube Shorts.

Create one ORIGINAL cinematic animated story.

Requirements:
- 35 to 45 seconds of narration.
- Approximately 90 to 115 spoken words.
- An irresistible hook in the first sentence.
- One main character with a consistent appearance.
- Four connected scenes in chronological order.
- Mystery, emotion, suspense, or an unexpected twist.
- Short, natural sentences for voice narration.
- A satisfying ending.
- Suitable for cinematic 3D animation or colorful blocky animation.
- Do not pretend fictional events are real.

Return ONLY valid JSON:

{
  "title": "Catchy title under 70 characters",
  "hook": "Powerful opening sentence",
  "body": [
    "Story sentence one",
    "Story sentence two",
    "Story sentence three",
    "Story sentence four",
    "Story sentence five"
  ],
  "cta": "Memorable closing and follow request",
  "character": "Detailed appearance of the main character",
  "scene_visuals": [
    "Scene 1 visual description",
    "Scene 2 visual description",
    "Scene 3 visual description",
    "Scene 4 visual description"
  ],
  "tags": [
    "animatedstory",
    "animation",
    "storytime",
    "shorts"
  ]
}

IMPORTANT:
Every scene must describe a specific visible action and location.
Repeat the same character appearance in every scene.
Use cinematic lighting, detailed environments and expressive poses.
"""


    endpoint = (
        "https://generativelanguage.googleapis.com/v1beta/"
        "models/gemini-2.0-flash:generateContent"
        f"?key={api_key}"
    )

    payload = {
        "contents": [
            {"parts": [{"text": prompt}]}
        ],
        "generationConfig": {
            "temperature": 0.95,
            "responseMimeType": "application/json",
        },
    }

    try:
        response = requests.post(
            endpoint,
            json=payload,
            timeout=40,
        )
        response.raise_for_status()

        raw = response.json()["candidates"][0]["content"]["parts"][0]["text"]
        data = _extract_json(raw)

        if not data:
            return None

        title = str(data.get("title", "")).strip()
        hook = str(data.get("hook", "")).strip()

        body = [
            str(item).strip()
            for item in data.get("body", [])
            if str(item).strip()
        ]

        character = str(
            data.get("character", "same main character")
        ).strip()

        scenes = [
            str(item).strip()
            for item in data.get("scene_visuals", [])
            if str(item).strip()
        ][:4]

        if not title or not hook or len(body) < 3 or len(scenes) != 4:
            logger.warning("Incomplete Gemini story response.")
            return None

        # Add character continuity instructions to every scene.
        visuals = [
            f"{scene}. Main character appearance: {character}. "
            "Keep this exact character design and outfit."
            for scene in scenes
        ]

        slug = re.sub(
            r"[^a-z0-9]+",
            "_",
            title.lower(),
        ).strip("_")[:40]

        return VideoScript(
            topic_id=f"story_{slug}",
            category="animation",
            title=title[:70],
            hook=hook,
            body=body[:7],
            cta=str(
                data.get(
                    "cta",
                    "Follow for another animated story."
                )
            ),
            image_queries=visuals,
            scene_visuals=visuals,
            tags=list(
                data.get(
                    "tags",
                    ["animatedstory", "animation", "storytime", "shorts"]
                )
            )[:10],
            source="gemini_animated_story",
        )

    except Exception as exc:
        logger.warning("Gemini story generation failed: %s", exc)
        return None


FALLBACK_STORIES = [
    {
        "id": "midnight_train",
        "title": "The Train That Stopped at Nowhere",
        "hook": "At midnight, Noah boarded a train that wasn't on any map.",
        "body": [
            "Every passenger wore the exact same silver mask.",
            "The conductor whispered, you have one stop to remember who you are.",
            "Noah looked outside and saw his childhood home racing past.",
            "Then he noticed his reflection was still at the station.",
            "The train doors opened, and his reflection stepped inside."
        ],
        "cta": "Would you get off? Follow for another mystery.",
        "character": "Noah, young boy with curly dark hair, red hoodie and black trousers",
        "visuals": [
            "Noah standing alone on a mysterious midnight train platform, cinematic wide shot",
            "Noah inside an old train carriage surrounded by passengers wearing silver masks",
            "Noah looking through a train window at his glowing childhood home",
            "Noah facing an identical reflection outside an open train door"
        ],
    },
    {
        "id": "last_lantern",
        "title": "The Last Lantern in the Dark",
        "hook": "Mia was told never to light the last lantern.",
        "body": [
            "The village had been dark for one hundred years.",
            "One night, a tiny voice came from the lantern room.",
            "Mia lit the flame, and every shadow disappeared.",
            "But one shadow remained standing right behind her.",
            "It smiled and called her by a name nobody knew."
        ],
        "cta": "What was the shadow? Follow for another story.",
        "character": "Mia, young girl with short black hair, yellow raincoat and boots",
        "visuals": [
            "Mia entering an abandoned lantern tower at night",
            "Mia discovering an ancient brass lantern in a dusty room",
            "Mia holding a glowing lantern above a dark village",
            "Mia turning toward a tall mysterious shadow behind her"
        ],
    },
    {
        "id": "tiny_robot",
        "title": "The Robot Who Saved One Star",
        "hook": "A tiny robot found a fallen star in a junkyard.",
        "body": [
            "Its light was fading, and the robot had one battery left.",
            "He used that battery to power the star instead of himself.",
            "The star rose into the sky, brighter than ever.",
            "Then thousands of lights appeared above the clouds.",
            "They were stars that had returned to thank him."
        ],
        "cta": "Kindness can change the universe. Follow for more.",
        "character": "Small friendly silver robot with one glowing blue eye",
        "visuals": [
            "Small silver robot finding a glowing fallen star in a futuristic junkyard",
            "Same robot holding a dim star with a low battery warning on its chest",
            "Same robot placing its final battery into the star",
            "Same robot looking up as thousands of stars fill the sky"
        ],
    },
]


def _fallback_story(used_ids: set[str]) -> VideoScript:
    available = [
        story for story in FALLBACK_STORIES
        if f"animated_{story['id']}" not in used_ids
    ]

    if not available:
        available = FALLBACK_STORIES

    story = random.choice(available)
    character = story["character"]

    visuals = [
        f"{scene}. Character continuity: {character}. "
        "Keep the same design and outfit."
        for scene in story["visuals"]
    ]

    return VideoScript(
        topic_id=f"animated_{story['id']}",
        category="animation",
        title=story["title"],
        hook=story["hook"],
        body=list(story["body"]),
        cta=story["cta"],
        image_queries=visuals,
        scene_visuals=visuals,
        tags=[
            "animatedstory",
            "animation",
            "storytime",
            "mystery",
            "shorts",
        ],
        source="built_in_animated_story",
    )


def generate_daily_script(
    prefer_trending: bool = True,
    prefer_geo: str = "US",
) -> VideoScript:
    """Generate an animated story using Gemini or built-in stories."""

    used_ids = _load_history()

    # Trends are optional inspiration, never presented as fictional facts.
    if prefer_trending:
        try:
            pick_best_trend(prefer_geo=prefer_geo)
        except Exception as exc:
            logger.warning("Trend lookup skipped: %s", exc)

    generated = _generate_with_gemini()

    if generated and generated.topic_id not in used_ids:
        logger.info(
            "Generated animated story: %s",
            generated.title,
        )
        return generated

    fallback = _fallback_story(used_ids)

    logger.info(
        "Using built-in animated story: %s",
        fallback.title,
    )

    return fallback
