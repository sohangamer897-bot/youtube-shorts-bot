"""Generates natural neural voiceovers and synced ASS captions using free edge-tts."""

from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import List

import edge_tts

logger = logging.getLogger(__name__)

DEFAULT_VOICE = "en-US-ChristopherNeural"
DEFAULT_RATE = "+8%"


@dataclass
class WordTiming:
    text: str
    start: float  # seconds
    end: float    # seconds


def _fmt_ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours}:{minutes:02d}:{secs:05.2f}"


def _escape_ass(text: str) -> str:
    return text.replace("{", "(").replace("}", ")").replace("\\", "")


async def _synthesize_async(
    text: str,
    audio_path: Path,
    voice: str,
    rate: str,
) -> List[WordTiming]:
    try:
        communicate = edge_tts.Communicate(
            text=text, voice=voice, rate=rate, boundary="WordBoundary"
        )
    except TypeError:
        communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    word_timings: List[WordTiming] = []

    with audio_path.open("wb") as f:
        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                f.write(chunk["data"])
            elif ctype == "WordBoundary":
                offset_s = chunk["offset"] / 10_000_000.0
                dur_s = max(0.08, chunk["duration"] / 10_000_000.0)
                word_timings.append(
                    WordTiming(
                        text=str(chunk["text"]).strip(),
                        start=offset_s,
                        end=offset_s + dur_s,
                    )
                )

    return word_timings


def _build_ass_captions(
    word_timings: List[WordTiming],
    ass_path: Path,
    fallback_text: str,
    duration_s: float,
    words_per_chunk: int = 3,
) -> Path:
    """Create bold, mobile-friendly Shorts captions with active-word highlight."""
    header = """[Script Info]
Title: YouTube Shorts Auto Captions
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,78,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,2,0,1,6,3,2,80,80,430,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]

    if not word_timings:
        words = [w for w in fallback_text.split() if w.strip()]
        if words:
            step = max(0.18, duration_s / len(words))
            word_timings = [
                WordTiming(text=w, start=i * step, end=(i + 1) * step)
                for i, w in enumerate(words)
            ]

    for i in range(0, len(word_timings), words_per_chunk):
        chunk = word_timings[i : i + words_per_chunk]
        for active_idx, wt in enumerate(chunk):
            start_s = wt.start
            end_s = (
                chunk[active_idx + 1].start
                if active_idx + 1 < len(chunk)
                else max(wt.end, wt.start + 0.16)
            )
            styled_words = []
            for j, w in enumerate(chunk):
                clean = _escape_ass(w.text).upper()
                if j == active_idx:
                    styled_words.append(r"{\c&H0026E0FF&\fscx108\fscy108}" + clean + r"{\r}")
                else:
                    styled_words.append(clean)
            text_line = " ".join(styled_words)
            lines.append(
                f"Dialogue: 0,{_fmt_ass_time(start_s)},{_fmt_ass_time(end_s)},Default,,0,0,0,,{text_line}\n"
            )

    ass_path.write_text("".join(lines), encoding="utf-8")
    return ass_path


def generate_voiceover_and_captions(
    text: str,
    audio_path: Path,
    ass_path: Path,
    voice: str | None = None,
    rate: str | None = None,
) -> tuple[Path, Path]:
    """Generate MP3 narration and matching ASS karaoke-style captions."""
    selected_voice = voice or os.getenv("TTS_VOICE", DEFAULT_VOICE)
    selected_rate = rate or os.getenv("TTS_RATE", DEFAULT_RATE)
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    ass_path.parent.mkdir(parents=True, exist_ok=True)

    logger.info("Synthesizing voiceover with %s (rate %s)...", selected_voice, selected_rate)
    word_timings = asyncio.run(_synthesize_async(text, audio_path, selected_voice, selected_rate))
    est_duration = word_timings[-1].end if word_timings else max(8.0, len(text.split()) * 0.4)
    _build_ass_captions(word_timings, ass_path, fallback_text=text, duration_s=est_duration)
    logger.info("Voiceover saved (%s, %d timed words)", audio_path.name, len(word_timings))
    return audio_path, ass_path