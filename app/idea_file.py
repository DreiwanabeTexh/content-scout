"""Builds the file the user hands to their own AI."""
import re

from .config import PROMPTS
from .transcript import as_text, clock

MODES = ("similar", "different", "both")
LANGUAGES = ("English", "Tagalog", "Taglish")
ORIGINS = {"creator": "captions written by the creator",
           "automatic": "automatic captions, so names and some words may be wrong"}


def _prompt(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8").strip()


def _source(record: dict) -> str:
    v, t = record["video"], record["transcript"]
    origin = ORIGINS.get(t["origin"], "speech recognition, so names and some words may be wrong")
    rows = [("Title", v["title"]), ("Channel", v["channel"]), ("Link", v["url"]), ("Published", v["published"]),
            ("Length", clock(v["duration"]) if v["duration"] else ""),
            ("Views", f"{v['views']:,}" if v["views"] else ""), ("Spoken language", t["language"]),
            ("Transcript from", origin)]
    parts = ["\n".join(f"- {k}: {val}" for k, val in rows if val)]
    if v["chapters"]:
        parts.append("### Chapters\n\n" + "\n".join(f"- [{clock(c['start'])}] {c['title']}" for c in v["chapters"]))
    if v["description"]:
        parts.append("### Description\n\n" + v["description"][:3000])
    return "\n\n".join(parts)


def material(record: dict) -> str:
    body = ["--- SOURCE MATERIAL STARTS ---", "## Source video\n\n" + _source(record)]
    if record.get("summary"):
        body.append("## Summary made earlier by an AI\n\n" + record["summary"]["text"])
    body += ["## Full transcript\n\n" + as_text(record["transcript"]["blocks"]), "--- SOURCE MATERIAL ENDS ---"]
    return "\n\n".join(body)


def build(record: dict, mode: str = "both", niche: str = "", length: str = "", language: str = "English") -> str:
    mode = mode if mode in MODES else "both"
    about = [f"- Write your answer in: {language if language in LANGUAGES else 'English'}"]
    if niche.strip():
        about.append(f"- My channel or niche: {niche.strip()[:300]}")
    if length.strip():
        about.append(f"- Target video length: {length.strip()[:60]}")
    parts = ["# Content idea request", _prompt("base"), "## About my content\n\n" + "\n".join(about),
             "## What kind of ideas I want\n\n" + _prompt(mode), "## Rules\n\n" + _prompt("rules")]
    if record["transcript"]["sparse"]:
        parts.append("**Note:** this video has little speech. The transcript may miss what was only shown. "
                     "Say so where it matters.")
    closing = "Now follow the request at the top of this file, using the source material above."
    return "\n\n".join([*parts, material(record), closing]) + "\n"


def filename(record: dict, mode: str) -> str:
    """A readable name: the video's title, cut at a whole word, then the kind of ideas."""
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", record["video"]["title"])  # not allowed in Windows names
    title = re.sub(r"\s+", " ", title).strip(" .…'")
    if len(title) > 60:
        title = title[:61].rsplit(" ", 1)[0][:60].rstrip(" .,…-'")
    kind = {"similar": "Similar ideas", "different": "Different perspective ideas"}.get(mode, "Mixed ideas")
    return f"{title or 'Video'} - {kind}.md"
