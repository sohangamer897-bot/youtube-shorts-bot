"""Builds 1080x1920 vertical YouTube Shorts videos using Pillow and FFmpeg."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import List

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

logger = logging.getLogger(__name__)

TARGET_W = 1080
TARGET_H = 1920
FPS = 30


def _run_cmd(cmd: List[str], label: str) -> subprocess.CompletedProcess:
    logger.debug("Running %s: %s", label, " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{label} failed:\n{result.stderr[-1500:]}")
    return result


def get_audio_duration(audio_path: Path) -> float:
    """Measure exact duration of an audio file using ffprobe."""
    res = _run_cmd(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        "ffprobe duration",
    )
    return float(res.stdout.strip())


def prepare_vertical_frame(src: Path, dest: Path) -> Path:
    """Create a polished 1080x1920 image with blurred backdrop if aspect ratio differs."""
    with Image.open(src) as img:
        img = img.convert("RGB")
        # Full-bleed blurred background so there are never black bars
        bg = ImageOps.fit(img, (TARGET_W, TARGET_H), method=Image.Resampling.LANCZOS)
        bg = bg.filter(ImageFilter.GaussianBlur(radius=32))
        bg = ImageEnhance.Brightness(bg).enhance(0.55)

        src_ratio = img.width / img.height
        target_ratio = TARGET_W / TARGET_H
        if src_ratio > target_ratio * 1.15:
            # Landscape image: place crisp foreground prominently in center-upper frame
            fg_w = TARGET_W
            fg_h = int(fg_w / src_ratio)
            fg = img.resize((fg_w, fg_h), Image.Resampling.LANCZOS)
            y_pos = max(120, int((TARGET_H - fg_h) * 0.42))
            bg.paste(fg, (0, y_pos))
            canvas = bg
        else:
            canvas = ImageOps.fit(img, (TARGET_W, TARGET_H), method=Image.Resampling.LANCZOS)
            canvas = ImageEnhance.Contrast(canvas).enhance(1.08)
            canvas = ImageEnhance.Brightness(canvas).enhance(0.88)

    # Dark vignette + lower gradient so captions stay ultra-readable
    overlay = Image.new("RGBA", (TARGET_W, TARGET_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for y in range(int(TARGET_H * 0.50), TARGET_H):
        progress = (y - TARGET_H * 0.50) / (TARGET_H * 0.50)
        alpha = int(185 * (progress ** 1.4))
        draw.line([(0, y), (TARGET_W, y)], fill=(0, 0, 0, alpha))

    # Subtle top darkening for clean framing
    for y in range(0, 260):
        alpha = int(110 * (1 - y / 260))
        draw.line([(0, y), (TARGET_W, y)], fill=(0, 0, 0, alpha))

    out = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
    out.save(dest, "JPEG", quality=93)
    return dest


def _escape_ffmpeg_filter_path(path: Path) -> str:
    # Escape backslashes, colons, and single quotes for ffmpeg subtitles/ass filter
    s = str(path.resolve())
    s = s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    return s


def build_short_video(
    images: List[Path],
    audio_path: Path,
    ass_path: Path,
    output_path: Path,
    work_dir: Path,
) -> Path:
    """Assemble vertical animated Short with Ken Burns zoom, captions, and subtle space drone."""
    if not images:
        raise ValueError("No images provided to build_short_video")

    work_dir.mkdir(parents=True, exist_ok=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    duration = get_audio_duration(audio_path)
    total_duration = duration + 0.6  # tiny breathing room at the end
    clip_dur = total_duration / len(images)
    clip_frames = max(int(round(clip_dur * FPS)), FPS)

    clip_paths: List[Path] = []
    for idx, img_path in enumerate(images):
        framed = work_dir / f"framed_{idx:02d}.jpg"
        prepare_vertical_frame(img_path, framed)
        clip_path = work_dir / f"clip_{idx:02d}.mp4"

        # Alternate zoom-in and zoom-out for dynamic motion
        if idx % 2 == 0:
            zoom_expr = "min(zoom+0.0012,1.12)"
        else:
            zoom_expr = "if(eq(on,1),1.12,max(1.0,zoom-0.0012))"

        vf = (
            f"zoompan=z='{zoom_expr}':d={clip_frames}:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"s={TARGET_W}x{TARGET_H}:fps={FPS},"
            f"format=yuv420p"
        )
        _run_cmd(
            [
                "ffmpeg", "-y",
                "-loop", "1",
                "-i", str(framed),
                "-vf", vf,
                "-t", f"{clip_dur:.3f}",
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-crf", "23",
                "-an",
                str(clip_path),
            ],
            f"build clip {idx}",
        )
        clip_paths.append(clip_path)

    concat_list = work_dir / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.resolve()}'" for p in clip_paths) + "\n",
        encoding="utf-8",
    )

    silent_video = work_dir / "silent.mp4"
    _run_cmd(
        [
            "ffmpeg", "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_list),
            "-c", "copy",
            str(silent_video),
        ],
        "concat clips",
    )

    # Generate subtle copyright-free ambient cosmic drone and mix under narration
    ass_escaped = _escape_ffmpeg_filter_path(ass_path)
    filter_complex = (
        f"[0:v]ass='{ass_escaped}'[v];"
        f"[2:a]volume=0.055,lowpass=f=420,afade=t=in:st=0:d=1.2,afade=t=out:st={max(0.5, total_duration-1.5):.2f}:d=1.5[bg];"
        f"[1:a]volume=1.12,apad=pad_dur=0.6[vo];"
        f"[vo][bg]amix=inputs=2:duration=first:dropout_transition=2[a]"
    )

    _run_cmd(
        [
            "ffmpeg", "-y",
            "-i", str(silent_video),
            "-i", str(audio_path),
            "-f", "lavfi",
            "-t", f"{total_duration:.3f}",
            "-i", "aevalsrc=0.4*sin(2*PI*55*t)+0.3*sin(2*PI*82.4*t)+0.2*sin(2*PI*110*t):s=44100",
            "-filter_complex", filter_complex,
            "-map", "[v]",
            "-map", "[a]",
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            "-movflags", "+faststart",
            str(output_path),
        ],
        "final mux with captions and audio",
    )
    logger.info("Final Short rendered: %s (%.1fs)", output_path, total_duration)
    return output_path