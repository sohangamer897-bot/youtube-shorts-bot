
"""Main entrypoint for generating and uploading a daily YouTube Short."""

from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import subprocess
from pathlib import Path

from src.script_generator import generate_daily_script, save_used_id
from src.uploader import upload_short
from src.video_builder import get_audio_duration
from src.voiceover import generate_voiceover_and_captions

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("main")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Daily YouTube Shorts Generator & Uploader"
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-trending", action="store_true")
    parser.add_argument("--geo", default=os.getenv("TRENDS_GEO", "US"))
    parser.add_argument(
        "--privacy",
        default=os.getenv("YOUTUBE_PRIVACY", "public"),
        choices=["public", "unlisted", "private"],
    )
    parser.add_argument("--output-dir", default="output")
    return parser.parse_args()


def run_command(command: list[str], label: str) -> None:
    logger.info("%s", label)

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
    )

    if result.stdout.strip():
        logger.info("Command output:\n%s", result.stdout[-3000:])

    if result.stderr.strip():
        logger.info("Command messages:\n%s", result.stderr[-3000:])

    if result.returncode != 0:
        raise RuntimeError(
            f"{label} failed:\n{result.stderr[-4000:]}"
        )


def render_roblox_short(
    audio_path: Path,
    ass_path: Path,
    output_path: Path,
    work_dir: Path,
) -> None:
    """Render Blender animation and combine it with narration and captions."""

    work_dir.mkdir(parents=True, exist_ok=True)

    duration = get_audio_duration(audio_path) + 0.7
    raw_video = work_dir / "roblox_animation.mp4"

    run_command(
        [
            "blender",
            "-b",
            "--python",
            "blender_scene.py",
            "--",
            "--output",
            str(raw_video),
            "--duration",
            str(duration),
        ],
        "Rendering Roblox-style 3D animation",
    )

    # Blender may append an additional video extension.
    # Find the actual rendered file if the expected path is missing.
    if not raw_video.exists() or raw_video.stat().st_size == 0:
        candidates = [
            path
            for path in raw_video.parent.glob("roblox_animation*")
            if path.is_file() and path.stat().st_size > 0
        ]

        if len(candidates) == 1:
            candidates[0].replace(raw_video)
            logger.info("Found Blender video at: %s", raw_video)
        else:
            found = [str(path) for path in candidates]
            raise RuntimeError(
                "Blender finished but the expected video was not found. "
                f"Files found: {found}"
            )

    logger.info(
        "Blender video ready: %s (%s bytes)",
        raw_video,
        raw_video.stat().st_size,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)

    ass_filter = (
        str(ass_path.resolve())
        .replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
    )

    video_filter = (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,"
        f"ass='{ass_filter}',"
        "fps=120,format=yuv420p"
    )

    run_command(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_video),
            "-i",
            str(audio_path),
            "-vf",
            video_filter,
            "-af",
            f"volume=1.08,apad=pad_dur=0.7,atrim=duration={duration:.3f}",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-t",
            f"{duration:.3f}",
            "-r",
            "120",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(output_path),
        ],
        "Adding narration and captions to final video",
    )

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError("FFmpeg did not create the final video.")

    logger.info("Final video created: %s", output_path)


def main() -> int:
    args = parse_args()
    out_dir = Path(args.output_dir)
    work_dir = out_dir / "work"

    if work_dir.exists():
        shutil.rmtree(work_dir)

    work_dir.mkdir(parents=True, exist_ok=True)

    # 1. Generate the story.
    script = generate_daily_script(
        prefer_trending=not args.skip_trending,
        prefer_geo=args.geo,
    )

    logger.info("Topic: %s", script.title)
    logger.info("Hook: %s", script.hook)

    # 2. Generate narration and synchronized captions.
    audio_path = work_dir / "voiceover.mp3"
    ass_path = work_dir / "captions.ass"

    generate_voiceover_and_captions(
        script.full_narration,
        audio_path,
        ass_path,
    )

    # 3. Render the 3D animation and final video.
    video_path = out_dir / "latest.mp4"

    render_roblox_short(
        audio_path,
        ass_path,
        video_path,
        work_dir / "render",
    )

    # 4. Save metadata.
    metadata = {
        "topic_id": script.topic_id,
        "category": script.category,
        "source": script.source,
        "title": script.title,
        "description": script.description,
        "tags": script.tags,
        "narration": script.full_narration,
        "video_path": str(video_path),
        "visual_style": "Blender Roblox-style 3D animation",
        "fps": 120,
    }

    (out_dir / "metadata.json").write_text(
        json.dumps(metadata, indent=2) + "\n",
        encoding="utf-8",
    )

    # 5. Upload unless dry-run mode is enabled.
    if args.dry_run:
        logger.info(
            "Dry-run enabled; video ready at %s",
            video_path,
        )
    else:
        video_id = upload_short(
            video_path=video_path,
            title=script.title,
            description=script.description,
            tags=script.tags,
            privacy_status=args.privacy,
            category_id="27",
        )

        metadata["youtube_video_id"] = video_id
        metadata["youtube_url"] = (
            f"https://youtube.com/shorts/{video_id}"
        )

        (out_dir / "metadata.json").write_text(
            json.dumps(metadata, indent=2) + "\n",
            encoding="utf-8",
        )

        save_used_id(script.topic_id)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
