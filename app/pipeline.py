"""Link or file in, saved record out."""
from pathlib import Path

from . import source, store, transcript
from .config import WHISPER_MODEL, Cancelled, UserError


def _nothing(*_):
    return None


def process(job_id: str, *, url: str | None = None, file: Path | None = None, filename: str = "",
            listen: bool = False, model: str = WHISPER_MODEL, step=_nothing, progress=_nothing,
            cancelled=lambda: False) -> dict:
    """step(name) announces a stage; progress(0..1) reports movement inside it."""
    try:
        segments, origin, language, thumb = [], "", "", None
        if url:
            step("info")
            url = source.check_url(url)
            info = source.get_info(url)
            video = source.describe(info, url)
            thumb = source.fetch_thumb([info.get("thumbnail")])
            if not listen:
                step("captions")
                for kind, lang, formats in source.pick_captions(info):
                    got = source.fetch_caption(formats)
                    segments = transcript.parse(*got) if got else []
                    if segments:
                        origin, language = kind, lang
                        break
        else:
            video = {"title": Path(filename).stem or "Uploaded video", "channel": "", "url": "",
                     "site": "Uploaded file", "published": "", "duration": 0, "views": None,
                     "description": "", "chapters": []}
        if cancelled():
            raise Cancelled
        if not segments:
            if url:
                step("audio")
                file = source.download_audio(video["url"], job_id, progress, cancelled)
            step("listen")
            segments, language, length = transcript.transcribe(file, model, progress, cancelled)
            origin = f"whisper {model}"
            video["duration"] = video["duration"] or length
        blocks = transcript.group(segments)
        words = transcript.word_count(blocks)
        if not words:
            raise UserError("No speech was found in this video, so there is nothing to analyze.")
        minutes = max(video["duration"] / 60, 0.5)
        old = store.find(video["url"]) or {}
        record = store.save({
            **({"id": old["id"]} if old else {}),
            "video": video,
            "transcript": {"blocks": blocks, "origin": origin, "language": language, "words": words,
                           "sparse": words / minutes < 25},
            "summary": old.get("summary"),
        })
        if thumb:
            store.thumb(record["id"]).write_bytes(thumb)
        return record
    finally:
        source.clean_tmp(job_id)
