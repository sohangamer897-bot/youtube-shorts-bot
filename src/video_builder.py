
"""Cinematic 1080x1920 YouTube Shorts renderer with 120 FPS animation."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import List

from PIL import (
    Image,
    ImageDraw,
    ImageEnhance,
    ImageFilter,
    ImageOps,
)

logger = logging.getLogger(__name__)

TARGET_W = 1080
TARGET_H = 1920
FPS = 120
TRANSITION_SECONDS = 0.35


def _run_cmd(cmd: List[str], label: str) -> subprocess.CompletedProcess:
    logger.debug("Running %s: %s", label, " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        raise RuntimeError(
            f"{label} failed:\n{result.stderr[-2500:]}"
        )

    return result


def get_audio_duration(audio_path: Path) -> float:
    """Measure the exact duration of an audio file."""

    result = _run_cmd(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        "ffprobe duration",
    )

    return float(result.stdout.strip())


def prepare_vertical_frame(src: Path, dest: Path) -> Path:
    """Prepare a polished vertical image with a blurred background."""

    with Image.open(src) as source:
        img = ImageOps.exif_transpose(source).convert("RGB")

        bg = ImageOps.fit(
            img,
            (TARGET_W, TARGET_H),
            method=Image.Resampling.LANCZOS,
        )

        bg = bg.filter(ImageFilter.GaussianBlur(radius=38))
        bg = ImageEnhance.Brightness(bg).enhance(0.42)

        ratio = img.width / img.height
        target_ratio = TARGET_W / TARGET_H

        if ratio > target_ratio:
            fg_h = int(TARGET_W / ratio)

            fg = img.resize(
                (TARGET_W, fg_h),
                Image.Resampling.LANCZOS,
            )

            y = max(90, int((TARGET_H - fg_h) * 0.40))
            y = min(TARGET_H - fg_h, y)

            bg.paste(fg, (0, y))
            canvas = bg

        else:
            canvas = ImageOps.fit(
                img,
                (TARGET_W, TARGET_H),
                method=Image.Resampling.LANCZOS,
            )

        canvas = ImageEnhance.Contrast(canvas).enhance(1.10)
        canvas = ImageEnhance.Color(canvas).enhance(1.08)
        canvas = ImageEnhance.Brightness(canvas).enhance(0.92)

    overlay = Image.new(
        "RGBA",
        (TARGET_W, TARGET_H),
        (0, 0, 0, 0),
    )

    draw = ImageDraw.Draw(overlay)

    # Darken the top slightly.
    for y in range(310):
        alpha = int(95 * (1 - y / 310))
        draw.line(
            (0, y, TARGET_W, y),
            fill=(0, 0, 0, alpha),
        )

    # Dark caption-safe lower area.
    for y in range(int(TARGET_H * 0.58), TARGET_H):
        progress = max(
            0.0,
            (y - TARGET_H * 0.58) / (TARGET_H * 0.42),
        )

        alpha = int(175 * progress ** 1.35)

        draw.line(
            (0, y, TARGET_W, y),
            fill=(0, 0, 0, alpha),
        )

    frame = Image.alpha_composite(
        canvas.convert("RGBA"),
        overlay,
    ).convert("RGB")

    frame.save(
        dest,
        "JPEG",
        quality=95,
        optimize=True,
    )

    return dest


def _escape_ffmpeg_filter_path(path: Path) -> str:
    value = str(path.resolve())

    return (
        value
        .replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
    )


def _make_scene(
    image_path: Path,
    clip_path: Path,
    frames: int,
    scene_index: int,
) -> None:
    """Create a scene with animated camera movement."""

    direction = 1 if scene_index % 2 == 0 else -1

    if direction > 0:
        zoom = "min(1.0+0.00015*on,1.10)"
    else:
        zoom = "max(1.10-0.00015*on,1.0)"

    x_expr = (
        f"(iw-iw/zoom)/2+{direction}*0.035*"
        f"(iw-iw/zoom)*on/{max(frames, 1)}"
    )

    y_expr = (
        f"(ih-ih/zoom)/2-0.025*"
        f"(ih-ih/zoom)*on/{max(frames, 1)}"
    )

    video_filter = (
        f"zoompan=z='{zoom}':"
        f"x='{x_expr}':"
        f"y='{y_expr}':"
        f"d=1:"
        f"s={TARGET_W}x{TARGET_H}:"
        f"fps={FPS},"
        "eq=contrast=1.035:saturation=1.06:brightness=0.008,"
        "unsharp=5:5:0.35:3:3:0.0,"
        "noise=alls=2:allf=t+u,"
        "format=yuv420p"
    )

    _run_cmd(
        [
            "ffmpeg",
            "-y",
            "-loop", "1",
            "-i", str(image_path),
            "-vf", video_filter,
            "-frames:v", str(frames),
            "-an",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-r", str(FPS),
            str(clip_path),
        ],
        f"render animated scene {scene_index + 1}",
    )


def build_short_video(
    images: List[Path],
    audio_path: Path,
    ass_path: Path,
    output_path: Path,
    work_dir: Path,
) -> Path:
    """Build a vertical Short with 120 FPS motion and captions."""

    if not images:
        raise ValueError(
            "No images provided to build_short_video"
        )

    work_dir.mkdir(parents=True, exist_ok=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    narration_duration = get_audio_duration(audio_path)
    total_duration = narration_duration + 0.6

    scene_count = len(images)

    transition = min(
        TRANSITION_SECONDS,
        max(0.12, total_duration / (scene_count * 5)),
    )

    scene_duration = (
        total_duration + transition * (scene_count - 1)
    ) / scene_count

    scene_frames = max(
        int(round(scene_duration * FPS)),
        FPS,
    )

    actual_scene_duration = scene_frames / FPS
    actual_transition = int(round(transition * FPS)) / FPS

    scene_paths: List[Path] = []

    # Prepare and render every animated scene.
    for index, image_path in enumerate(images):

        framed = work_dir / f"framed_{index:02d}.jpg"

        prepare_vertical_frame(
            Path(image_path),
            framed,
        )

        clip = work_dir / f"scene_{index:02d}.mp4"

        _make_scene(
            framed,
            clip,
            scene_frames,
            index,
        )

        scene_paths.append(clip)

    # Join scenes using smooth crossfades.
    inputs: List[str] = []

    for clip in scene_paths:
        inputs.extend(["-i", str(clip)])

    filters: List[str] = []

    current_label = "[0:v]"

    offset = actual_scene_duration - actual_transition

    for index in range(1, scene_count):

        next_label = f"[xf{index}]"
        start = offset * index

        filters.append(
            f"{current_label}[{index}:v]"
            f"xfade=transition=fade:"
            f"duration={actual_transition:.4f}:"
            f"offset={start:.4f}"
            f"{next_label}"
        )

        current_label = next_label

    # Add subtitles and gentle opening/ending fades.
    ass_escaped = _escape_ffmpeg_filter_path(ass_path)

    filters.append(
        f"{current_label}"
        f"ass='{ass_escaped}',"
        "fade=t=in:st=0:d=0.25,"
        f"fade=t=out:"
        f"st={max(0.25, total_duration - 0.35):.3f}:"
        "d=0.35,"
        f"fps={FPS},"
        "format=yuv420p[v]"
    )

    # Narration and subtle background ambience.
    audio_filter = (
        f"[{scene_count}:a]"
        "volume=1.08,"
        "apad=pad_dur=0.7,"
        f"atrim=duration={total_duration:.3f}"
        "[voice];"

        "aevalsrc="
        "0.30*sin(2*PI*55*t)+"
        "0.20*sin(2*PI*82.4*t)+"
        "0.12*sin(2*PI*110*t):"
        f"s=44100:d={total_duration:.3f},"
        "volume=0.035,"
        "lowpass=f=420,"
        "afade=t=in:st=0:d=1.0,"
        f"afade=t=out:"
        f"st={max(0.0, total_duration - 1.5):.3f}:"
        "d=1.5"
        "[ambience];"

        "[voice][ambience]"
        "amix=inputs=2:duration=first:"
        "dropout_transition=2[a]"
    )

    filter_complex = ";".join(
        filters + [audio_filter]
    )

    _run_cmd(
        [
            "ffmpeg",
            "-y",
            *inputs,
            "-i", str(audio_path),
            "-filter_complex", filter_complex,
            "-map", "[v]",
            "-map", "[a]",
            "-t", f"{total_duration:.3f}",
            "-r", str(FPS),
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-movflags", "+faststart",
            str(output_path),
        ],
        "final 120 FPS render",
    )

    logger.info(
        "Final Short rendered: %s (%.1fs, %d FPS)",
        output_path,
        total_duration,
        FPS,
    )

    return output_path
