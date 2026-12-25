"""Main entrypoint for generating and uploading a daily YouTube Short."""

from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
from pathlib import Path

from src.script_generator import generate_daily_script, save_used_id
from src.uploader import upload_short
from src.video_builder import build_short_video
from src.visuals import fetch_visuals
from src.voiceover import generate_voiceover_and_captions

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("main")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Daily YouTube Shorts Generator & Uploader")
    parser.add_argument("--dry-run", action="store_true", help="Build the video without uploading to YouTube")
    parser.add_argument("--skip-trending", action="store_true", help="Skip live trending check and use curated bank")
    parser.add_argument("--geo", default=os.getenv("TRENDS_GEO", "US"), help="Google Trends region code (e.g., US, NP, GB)")
    parser.add_argument("--privacy", default=os.getenv("YOUTUBE_PRIVACY", "public"), choices=["public", "unlisted", "private"])
    parser.add_argument("--output-dir", default="output", help="Directory to store output video and metadata")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    out_dir = Path(args.output_dir)
    work_dir = out_dir / "work"
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    # 1. Pick trending/curated topic and write hook-driven script
    script = generate_daily_script(prefer_trending=not args.skip_trending, prefer_geo=args.geo)
    logger.info("Topic: [%s] %s (source=%s)", script.category, script.title, script.source)
    logger.info("Hook: %s", script.hook)

    # 2. Fetch or generate visuals
    images = fetch_visuals(
        queries=script.image_queries,
        category=script.category,
        work_dir=work_dir / "images",
        target_count=4,
    )

    # 3. Synthesize voiceover and word-synced ASS captions
    audio_path = work_dir / "voiceover.mp3"
    ass_path = work_dir / "captions.ass"
    generate_voiceover_and_captions(script.full_narration, audio_path, ass_path)

    # 4. Render final 1080x1920 vertical video
    video_path = out_dir / "latest.mp4"
    build_short_video(
        images=images,
        audio_path=audio_path,
        ass_path=ass_path,
        output_path=video_path,
        work_dir=work_dir / "render",
    )

    # 5. Save metadata for inspection / GitHub Actions artifacts
    metadata = {
        "topic_id": script.topic_id,
        "category": script.category,
        "source": script.source,
        "title": script.title,
        "description": script.description,
        "tags": script.tags,
        "narration": script.full_narration,
        "video_path": str(video_path),
    }
    (out_dir / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

    # 6. Upload to YouTube unless dry-run
    if args.dry_run:
        logger.info("Dry-run enabled; skipping YouTube upload. Video ready at %s", video_path)
    else:
        video_id = upload_short(
            video_path=video_path,
            title=script.title,
            description=script.description,
            tags=script.tags,
            privacy_status=args.privacy,
            category_id="28" if script.category == "space" else "27",
        )
        metadata["youtube_video_id"] = video_id
        metadata["youtube_url"] = f"https://youtube.com/shorts/{video_id}"
        (out_dir / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        save_used_id(script.topic_id)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())