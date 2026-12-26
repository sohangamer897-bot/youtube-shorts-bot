
"""Fetch cinematic story visuals and create illustrated fallback scenes."""

from __future__ import annotations

import logging
import os
import random
from pathlib import Path
from typing import List, Optional

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance

logger = logging.getLogger(__name__)

HEADERS = {"User-Agent": "YouTubeShortsBot/2.0"}
WIDTH, HEIGHT = 1080, 1920


def _download_image(url: str, dest: Path) -> Optional[Path]:
    try:
        response = requests.get(
            url, headers=HEADERS, timeout=25
        )
        response.raise_for_status()

        dest.write_bytes(response.content)

        with Image.open(dest) as image:
            if image.width < 400 or image.height < 400:
                dest.unlink(missing_ok=True)
                return None

            image.convert("RGB").save(
                dest, "JPEG", quality=94, optimize=True
            )

        return dest

    except Exception as exc:
        logger.warning("Image download failed: %s", exc)
        dest.unlink(missing_ok=True)
        return None


def _search_pexels(query: str, count: int = 3) -> List[str]:
    api_key = os.getenv("PEXELS_API_KEY", "").strip()
    if not api_key:
        return []

    try:
        response = requests.get(
            "https://api.pexels.com/v1/search",
            headers={"Authorization": api_key},
            params={
                "query": query,
                "per_page": count + 2,
                "orientation": "portrait",
            },
            timeout=20,
        )
        response.raise_for_status()

        photos = response.json().get("photos", [])
        return [
            photo["src"]["large2x"]
            for photo in photos
            if photo.get("src", {}).get("large2x")
        ][:count]

    except Exception as exc:
        logger.warning("Pexels search failed: %s", exc)
        return []


def _search_wikimedia(query: str, count: int = 2) -> List[str]:
    try:
        response = requests.get(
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
                "iiurlwidth": 1600,
            },
            timeout=20,
        )
        response.raise_for_status()

        pages = response.json().get(
            "query", {}
        ).get("pages", {})

        urls = []

        for page in pages.values():
            info = page.get("imageinfo", [])
            if not info:
                continue

            item = info[0]
            if item.get("mime") not in (
                "image/jpeg", "image/png", "image/webp"
            ):
                continue

            url = item.get("thumburl") or item.get("url")
            if url:
                urls.append(url)

            if len(urls) >= count:
                break

        return urls

    except Exception as exc:
        logger.warning("Wikimedia search failed: %s", exc)
        return []


def _search_nasa(query: str, count: int = 2) -> List[str]:
    try:
        response = requests.get(
            "https://images-api.nasa.gov/search",
            headers=HEADERS,
            params={
                "q": query,
                "media_type": "image",
                "page_size": count + 3,
            },
            timeout=20,
        )
        response.raise_for_status()

        items = response.json().get(
            "collection", {}
        ).get("items", [])

        urls = []

        for item in items:
            for link in item.get("links", []):
                if link.get("render") == "image":
                    urls.append(link["href"])
                    break

            if len(urls) >= count:
                break

        return urls

    except Exception as exc:
        logger.warning("NASA search failed: %s", exc)
        return []


def generate_illustrated_scene(
    dest: Path,
    query: str = "",
    seed: int = 0,
) -> Path:
    """Create a cinematic illustrated fallback when searches fail."""

    rng = random.Random(seed)
    text = query.lower()

    if any(word in text for word in ("space", "planet", "galaxy", "alien")):
        top = (5, 8, 35)
        bottom = (35, 25, 90)
    elif any(word in text for word in ("forest", "jungle", "tree")):
        top = (8, 35, 35)
        bottom = (20, 85, 55)
    elif any(word in text for word in ("city", "street", "building")):
        top = (12, 18, 42)
        bottom = (75, 45, 75)
    else:
        top = (25, 35, 75)
        bottom = (155, 75, 65)

    image = Image.new("RGB", (WIDTH, HEIGHT))
    pixels = image.load()

    for y in range(HEIGHT):
        p = y / HEIGHT
        color = tuple(
            int(top[i] * (1 - p) + bottom[i] * p)
            for i in range(3)
        )
        for x in range(WIDTH):
            pixels[x, y] = color

    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)

    # Large atmospheric light source.
    glow_draw.ellipse(
        (280, 390, 800, 910),
        fill=(255, 190, 125, 100),
    )

    glow = glow.filter(ImageFilter.GaussianBlur(100))
    image = Image.alpha_composite(
        image.convert("RGBA"), glow
    )

    draw = ImageDraw.Draw(image)

    # Distant stars or atmospheric lights.
    for _ in range(180):
        x = rng.randint(0, WIDTH)
        y = rng.randint(0, 1250)
        radius = rng.choice([1, 2, 3])
        draw.ellipse(
            (x, y, x + radius, y + radius),
            fill=(235, 235, 255, 210),
        )

    # Layered mountain / landscape silhouettes.
    for layer in range(4):
        base = 1250 + layer * 170
        points = [(0, HEIGHT)]

        x = 0
        while x <= WIDTH:
            peak = base - rng.randint(80, 300)
            points.append((x, peak))
            x += rng.randint(100, 230)

        points.extend([(WIDTH, HEIGHT)])
        shade = 15 + layer * 12

        draw.polygon(
            points,
            fill=(shade, shade + 8, shade + 25, 255),
        )

    # Foreground silhouette.
    draw.rectangle(
        (0, 1680, WIDTH, HEIGHT),
        fill=(5, 8, 18, 255),
    )

    # A small mysterious character silhouette.
    cx = rng.randint(400, 680)
    draw.ellipse(
        (cx - 48, 1430, cx + 48, 1530),
        fill=(4, 5, 12, 255),
    )
    draw.polygon(
        [
            (cx - 65, 1520),
            (cx + 65, 1520),
            (cx + 110, 1780),
            (cx - 110, 1780),
        ],
        fill=(4, 5, 12, 255),
    )

    image = image.convert("RGB")
    image = ImageEnhance.Contrast(image).enhance(1.12)
    image.save(dest, "JPEG", quality=94, optimize=True)

    return dest


def fetch_visuals(
    queries: List[str],
    category: str,
    work_dir: Path,
    target_count: int = 4,
) -> List[Path]:
    """Fetch story visuals and fill missing scenes with illustrations."""

    work_dir.mkdir(parents=True, exist_ok=True)

    candidate_urls = []

    for query in queries:
        if not query.strip():
            continue

        candidate_urls.extend(
            _search_pexels(query, count=3)
        )
        candidate_urls.extend(
            _search_wikimedia(query, count=2)
        )

        if category.lower() == "space":
            candidate_urls.extend(
                _search_nasa(query, count=2)
            )

    # Remove duplicate URLs while preserving order.
    candidate_urls = list(dict.fromkeys(candidate_urls))

    saved = []
    used_urls = set()

    for url in candidate_urls:
        if len(saved) >= target_count:
            break

        if url in used_urls:
            continue

        used_urls.add(url)
        destination = work_dir / f"scene_{len(saved):02d}.jpg"

        result = _download_image(url, destination)

        if result:
            saved.append(result)
            logger.info(
                "Visual %d/%d downloaded",
                len(saved), target_count
            )

    # Create illustrated scenes instead of repeating one image.
    while len(saved) < target_count:
        index = len(saved)
        destination = work_dir / f"scene_{index:02d}.jpg"

        query = (
            queries[index % len(queries)]
            if queries else category
        )

        generate_illustrated_scene(
            destination,
            query=query,
            seed=index + 17,
        )

        saved.append(destination)

        logger.info(
            "Illustrated fallback scene %d/%d created",
            len(saved), target_count
        )

    return saved
