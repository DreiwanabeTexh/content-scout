"""Local history: one JSON file per video in data/videos/."""
import json
import re
import uuid
from datetime import datetime

from .config import VIDEOS


def _path(video_id: str):
    if not re.fullmatch(r"[0-9a-f]{12}", video_id):
        raise KeyError(video_id)
    return VIDEOS / f"{video_id}.json"


def save(record: dict) -> dict:
    VIDEOS.mkdir(parents=True, exist_ok=True)
    record.setdefault("id", uuid.uuid4().hex[:12])
    record.setdefault("saved", datetime.now().isoformat(timespec="seconds"))
    path = _path(record["id"])
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return record


def load(video_id: str) -> dict:
    path = _path(video_id)
    if not path.exists():
        raise KeyError(video_id)
    return json.loads(path.read_text(encoding="utf-8"))


def find(url: str) -> dict | None:
    """The saved record for this link, so studying it again updates it instead of adding a copy."""
    for row in listing() if url else []:
        record = load(row["id"])
        if record["video"]["url"] == url:
            return record
    return None


def thumb(video_id: str):
    """Where this video's picture is kept."""
    return _path(video_id).with_suffix(".thumb")


def delete(video_id: str) -> None:
    _path(video_id).unlink(missing_ok=True)
    thumb(video_id).unlink(missing_ok=True)


def listing() -> list[dict]:
    rows = []
    for p in VIDEOS.glob("*.json"):
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
            rows.append({"id": r["id"], "saved": r["saved"], "title": r["video"]["title"],
                         "channel": r["video"]["channel"], "duration": r["video"]["duration"],
                         "linked": bool(r["video"]["url"])})
        except (ValueError, KeyError):
            continue
    return sorted(rows, key=lambda r: r["saved"], reverse=True)
