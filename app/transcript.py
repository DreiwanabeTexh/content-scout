"""Turns captions or audio into clean, timestamped text."""
import html
import json
import re
from pathlib import Path

from .config import MODELS, THREADS, Cancelled, UserError

BLOCK_SECONDS = 30


def clock(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"


def _clean(text: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    text = re.sub(r"\[(?:music|musika|♪+)\]", " ", text, flags=re.I)  # noise; [laughter] etc. are kept
    return re.sub(r"\s+", " ", text.replace("\u200b", "")).strip()


def parse_json3(raw: str) -> list[dict]:
    out = []
    for event in json.loads(raw).get("events", []):
        text = _clean("".join(s.get("utf8", "") for s in event.get("segs") or []))
        if text:
            out.append({"start": event.get("tStartMs", 0) / 1000, "text": text})
    return out


_TIME = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})\s*-->")


def parse_cues(raw: str) -> list[dict]:
    """Read VTT or SRT, dropping the repeated lines that rolling captions produce."""
    out, last = [], ""
    for block in re.split(r"\n\s*\n", raw.replace("\r\n", "\n")):
        lines = block.split("\n")
        at = next((i for i, line in enumerate(lines) if _TIME.search(line)), None)
        if at is None:
            continue
        h, m, s, ms = _TIME.search(lines[at]).groups()
        start = int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000
        fresh = []
        for line in map(_clean, lines[at + 1:]):
            if line and line != last:
                fresh.append(line)
                last = line
        if fresh:
            out.append({"start": start, "text": " ".join(fresh)})
    return out


def parse(ext: str, raw: str) -> list[dict]:
    try:
        return parse_json3(raw) if ext == "json3" else parse_cues(raw)
    except (ValueError, AttributeError):
        return []


def group(segments: list[dict]) -> list[dict]:
    """Join short lines into blocks of about 30 seconds."""
    blocks = []
    for seg in segments:
        if blocks and seg["start"] - blocks[-1]["start"] < BLOCK_SECONDS:
            blocks[-1]["text"] += " " + seg["text"]
        else:
            blocks.append({"start": seg["start"], "text": seg["text"]})
    return blocks


def word_count(blocks: list[dict]) -> int:
    return sum(len(b["text"].split()) for b in blocks)


def as_text(blocks: list[dict]) -> str:
    return "\n\n".join(f"[{clock(b['start'])}] {b['text']}" for b in blocks)


_loaded: dict = {}


def _model(name: str):
    from faster_whisper import WhisperModel  # slow import, only needed here

    if name not in _loaded:
        _loaded.clear()
        try:
            _loaded[name] = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=THREADS,
                                         download_root=str(MODELS))
        except Exception as e:
            raise UserError(
                "The speech model could not be loaded. The first use needs internet to download it. Try again."
            ) from e
    return _loaded[name]


def transcribe(audio: Path, model: str, progress, cancelled) -> tuple[list[dict], str, float]:
    """Speech to text on this computer. Returns (segments, language, audio length)."""
    from faster_whisper.audio import decode_audio

    whisper = _model(model)
    try:
        sound = decode_audio(str(audio))
    except (OSError, ValueError, IndexError) as e:  # PyAV's errors are OSError or ValueError types
        raise UserError("No readable sound was found in this video. Try another file.") from e
    length = len(sound) / 16000
    if length < 1:
        raise UserError("No readable sound was found in this video. Try another file.")
    found, info = whisper.transcribe(sound, vad_filter=True, beam_size=1, condition_on_previous_text=False)
    segments = []
    for s in found:
        if cancelled():
            raise Cancelled
        if text := s.text.strip():
            segments.append({"start": s.start, "text": text})
        progress(min(1.0, s.end / length))
    return segments, info.language, length
