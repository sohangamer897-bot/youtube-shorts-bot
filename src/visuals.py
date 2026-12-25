"""Fetches high-resolution visuals from NASA, Wikimedia Commons, Pexels, or generates cosmic backgrounds."""

from __future__ import annotations

import logging
import os
import random
from pathlib import Path
from typing import List, Optional

import requests
from PIL import Image, ImageDraw, ImageFilter

logger = logging.getLogger(__name__)

HEADERS = {"User-Agent": "YouTubeShortsBot/1.0 (+https://github.com)"}


def _download_image(url: str, dest: Path) -> Optional[Path]:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=20, stream=True)
        resp.raise_for_status()
        content_type = resp.headers.get("Content-Type", "")
        if "image" not in content_type and not url.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            return None
        dest.write_bytes(resp.content)
        # Validate with Pillow
        with Image.open(dest) as img:
            if img.width < 300 or img.height < 300:
                dest.unlink(missing_ok=True)
                return None
            rgb = img.convert("RGB")
            rgb.save(dest, "JPEG", quality=92)
        return dest
    except Exception as exc:
        logger.debug("Image download failed (%s): %s", url, exc)
        dest.unlink(missing_ok=True)
        return None


def _search_pexels(query: str, count: int = 2) -> List[str]:
    api_key = os.getenv("PEXELS_API_KEY", "").strip()
    if not api_key:
        return []
    try:
        resp = requests.get(
            "https://api.pexels.com/v1/search",
            headers={"Authorization": api_key, **HEADERS},
            params={"query": query, "per_page": count + 2, "orientation": "portrait"},
            timeout=15,
        )
        resp.raise_for_status()
        photos = resp.json().get("photos", [])
        return [p["src"]["large2x"] for p in photos if "src" in p and "large2x" in p["src"]][:count]
    except Exception as exc:
        logger.warning("Pexels search failed for '%s': %s", query, exc)
        return []


def _search_nasa(query: str, count: int = 2) -> List[str]:
    try:
        resp = requests.get(
            "https://images-api.nasa.gov/search",
            headers=HEADERS,
            params={"q": query, "media_type": "image", "page_size": count + 4},
            timeout=15,
        )
        resp.raise_for_status()
        items = resp.json().get("collection", {}).get("items", [])
        urls: List[str] = []
        for item in items:
            links = item.get("links", [])
            for link in links:
                href = link.get("href", "")
                if href and link.get("render") == "image":
                    urls.append(href)
                    break
            if len(urls) >= count:
                break
        return urls
    except Exception as exc:
        logger.warning("NASA image search failed for '%s': %s", query, exc)
        return []


def _search_wikimedia(query: str, count: int = 2) -> List[str]:
    try:
        resp = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            headers=HEADERS,
            params={
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrsearch": f"{query} filetype:bitmap",
                "gsrnamespace": 6,
                "gsrlimit": count + 4,
                "prop": "imageinfo",
                "iiprop": "url|size|mime",
                "iiurlwidth": 1280,
            },
            timeout=15,
        )
        resp.raise_for_status()
        pages = resp.json().get("query", {}).get("pages", {})
        urls: List[str] = []
        for page in pages.values():
            info_list = page.get("imageinfo", [])
            if not info_list:
                continue
            info = info_list[0]
            mime = info.get("mime", "")
            if mime not in ("image/jpeg", "image/png", "image/webp"):
                continue
            url = info.get("thumburl") or info.get("url")
            if url:
                urls.append(url)
            if len(urls) >= count:
                break
        return urls
    except Exception as exc:
        logger.warning("Wikimedia search failed for '%s': %s", query, exc)
        return []


def generate_cosmic_fallback(dest: Path, seed: int = 0) -> Path:
    """Create a rich dark space/nebula vertical image as a guaranteed fallback."""
    rng = random.Random(seed)
    w, h = 1080, 1920
    img = Image.new("RGB", (w, h), (6, 9, 22))
    draw = ImageDraw.Draw(img, "RGBA")

    # Soft nebula glow blobs
    palettes = [
        [(30, 64, 175, 95), (124, 58, 237, 85), (14, 165, 233, 65)],
        [(153, 27, 27, 75), (217, 119, 6, 70), (76, 29, 149, 85)],
        [(17, 94, 89, 85), (37, 99, 235, 75), (139, 92, 246, 80)],
    ]
    colors = palettes[seed % len(palettes)]
    for col in colors:
        cx = rng.randint(150, w - 150)
        cy = rng.randint(250, h - 250)
        rx = rng.randint(320, 620)
        ry = rng.randint(320, 680)
        draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=col)

    img = img.filter(ImageFilter.GaussianBlur(radius=110))
    star_draw = ImageDraw.Draw(img)
    for _ in range(320):
        x = rng.randint(0, w - 1)
        y = rng.randint(0, h - 1)
        r = rng.choices([1, 2, 3], weights=[75, 20, 5])[0]
        brightness = rng.randint(165, 255)
        tint = (brightness, brightness, min(255, brightness + rng.randint(0, 20)))
        star_draw.ellipse((x - r, y - r, x + r, y + r), fill=tint)

    img.save(dest, "JPEG", quality=92)
    return dest


def fetch_visuals(
    queries: List[str],
    category: str,
    work_dir: Path,
    target_count: int = 4,
) -> List[Path]:
    """Download up to target_count valid images for the Short, using fallbacks if needed."""
    work_dir.mkdir(parents=True, exist_ok=True)
    candidate_urls: List[str] = []

    for q in queries:
        candidate_urls.extend(_search_pexels(q, count=2))
        if category == "space":
            candidate_urls.extend(_search_nasa(q, count=2))
            candidate_urls.extend(_search_wikimedia(q, count=1))
        else:
            candidate_urls.extend(_search_wikimedia(q, count=2))
            candidate_urls.extend(_search_nasa(q, count=1))

    # Deduplicate while preserving order
    seen = set()
    unique_urls = []
    for u in candidate_urls:
        if u not in seen:
            seen.add(u)
            unique_urls.append(u)

    saved: List[Path] = []
    for idx, url in enumerate(unique_urls):
        if len(saved) >= target_count:
            break
        dest = work_dir / f"scene_{len(saved):02d}.jpg"
        result = _download_image(url, dest)
        if result:
            saved.append(result)
            logger.info("Downloaded visual %d/%d from %s", len(saved), target_count, url)

    while len(saved) < target_count:
        dest = work_dir / f"scene_{len(saved):02d}.jpg"
        generate_cosmic_fallback(dest, seed=len(saved) + random.randint(1, 999))
        saved.append(dest)
        logger.info("Generated cosmic fallback visual %d/%d", len(saved), target_count)

    return saved