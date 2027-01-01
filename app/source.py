"""Everything that talks to video sites: video info, captions and audio."""
import ipaddress
import re
import socket
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp

from .config import TMP, Cancelled, UserError, node_path


def check_url(url: str) -> str:
    """Accept only ordinary public web links, never addresses on the home network."""
    url = url.strip()
    if url and "://" not in url:
        url = "https://" + url
    try:
        parts = urlparse(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        host = None
    if not host or parts.scheme not in ("http", "https") or parts.username:
        raise UserError("That doesn't look like a video link. Paste the full link, starting with https://")
    try:
        found = {a[4][0] for a in socket.getaddrinfo(host, port or 443, type=socket.SOCK_STREAM)}
    except (socket.gaierror, UnicodeError):
        raise UserError(f"Could not reach {host}. Check the link and your internet connection.")
    if not all(ipaddress.ip_address(ip.split("%")[0]).is_global for ip in found):
        raise UserError("That link points to a private address, not a public website.")
    return url


class _Quiet:
    """yt-dlp prints errors itself unless it is given a logger; we explain them instead."""

    def debug(self, msg): pass
    def info(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


def _options(**extra) -> dict:
    opts = {
        "quiet": True,
        "logger": _Quiet(),
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        # A channel or playlist link must not trigger reading every video in it.
        "extract_flat": "in_playlist",
        "playlist_items": "1",
        "socket_timeout": 30,
        "color": "never",
    }
    if node := node_path():
        opts["js_runtimes"] = {"node": {"path": node}}
    return opts | extra


def explain(error: Exception) -> str:
    """Turn a yt-dlp error into advice."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", str(error))
    low = text.lower()
    upload = "You can still use it by uploading the video or audio file."
    rules = [
        (("impersonat",), "This site blocks apps like this one. " + upload),
        (("private video", "video is private"), "This video is private. " + upload),
        (("not a bot", "http error 429", "too many requests"),
         "The site is limiting requests from your connection. Wait a while and try again. " + upload),
        (("confirm your age", "age-restricted", "age restricted"), "This video is age-restricted. " + upload),
        (("members-only", "join this channel"), "This video is for channel members only."),
        (("log in", "login", "sign in", "cookies", "registered users"),
         "This video needs a login, so the app can't read it. " + upload),
        (("getaddrinfo", "timed out", "connection refused", "network is unreachable", "failed to resolve"),
         "Could not reach the site. Check your internet connection and try again."),
        (("unsupported url",), "No video was found at that link. Open the video itself and copy its link."),
        (("unavailable", "has been removed", "404", "not available"),
         "This video is unavailable. It may be deleted, blocked in your country, or the link may be wrong."),
    ]
    for keys, message in rules:
        if any(k in low for k in keys):
            return message
    detail = text.replace("ERROR: ", "").split("; please report")[0].strip()[:200]
    return f"The site would not give us this video ({detail}). Updating the app may fix it. {upload}"


def get_info(url: str) -> dict:
    try:
        with yt_dlp.YoutubeDL(_options(skip_download=True)) as ydl:
            info = ydl.extract_info(url, download=False)
    except yt_dlp.utils.YoutubeDLError as e:
        raise UserError(explain(e)) from e
    if info and info.get("_type") == "playlist":
        # Some sites wrap a single post's video in a one-item list.
        full = [e for e in info.get("entries") or [] if e and e.get("formats")]
        if not full:
            raise UserError("That link is a playlist or channel. Open one video and paste its link.")
        info = full[0]
    if not info:
        raise UserError("No video was found at that link.")
    if info.get("live_status") in ("is_live", "is_upcoming") or info.get("is_live"):
        raise UserError("This is a live or upcoming stream. Try again after it ends.")
    return info


def describe(info: dict, url: str) -> dict:
    """Keep only the details we show and export."""
    date = info.get("upload_date") or ""
    return {
        "title": info.get("title") or "Untitled video",
        "channel": info.get("channel") or info.get("uploader") or "",
        "url": info.get("webpage_url") or url,
        "site": info.get("extractor_key") or "",
        "published": f"{date[:4]}-{date[4:6]}-{date[6:8]}" if len(date) == 8 else "",
        "duration": info.get("duration") or 0,
        "views": info.get("view_count"),
        "description": (info.get("description") or "").strip(),
        "chapters": [
            {"start": c.get("start_time") or 0, "title": c.get("title") or ""}
            for c in info.get("chapters") or []
        ],
    }


def image_type(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def fetch_thumb(urls: list) -> bytes | None:
    """The first picture that downloads. A video without one is still fine, so nothing is raised."""
    for url in filter(None, urls):
        try:
            with yt_dlp.YoutubeDL(_options()) as ydl:
                data = ydl.urlopen(check_url(url)).read(5_000_000)
        except Exception:
            continue
        if image_type(data):
            return data
    return None


def find_thumb(url: str) -> bytes | None:
    """The picture for a video saved before pictures were kept."""
    if m := re.search(r"youtube\.com/watch\?v=([\w-]{11})", url):
        return fetch_thumb([f"https://i.ytimg.com/vi/{m[1]}/{size}.jpg" for size in ("maxresdefault", "mqdefault")])
    try:
        return fetch_thumb([get_info(check_url(url)).get("thumbnail")])
    except UserError:
        return None


def pick_captions(info: dict) -> list[tuple[str, str, list]]:
    """Caption tracks worth trying, best first: (kind, language, formats).

    Only the language actually spoken counts. Machine-translated tracks are never used.
    """
    manual = {k: v for k, v in (info.get("subtitles") or {}).items() if k != "live_chat" and v}
    auto = info.get("automatic_captions") or {}
    original = next((k for k in auto if k.endswith("-orig")), None)
    spoken = info.get("language") or (original or "").removesuffix("-orig")
    tracks = []
    if spoken:
        base = spoken.split("-")[0]
        match = spoken if spoken in manual else next((k for k in manual if k.split("-")[0] == base), None)
        if match:
            tracks.append(("creator", match, manual[match]))
    elif len(manual) == 1:
        lang, formats = next(iter(manual.items()))
        tracks.append(("creator", lang, formats))
    if original:
        tracks.append(("automatic", original.removesuffix("-orig"), auto[original]))
    elif spoken in auto:
        tracks.append(("automatic", spoken, auto[spoken]))
    return tracks


def fetch_caption(formats: list) -> tuple[str, str] | None:
    """Download one caption track as (format, text), or None if the site refuses."""
    for ext in ("json3", "vtt", "srt"):
        for f in formats:
            if f.get("ext") != ext:
                continue
            if f.get("data"):
                return ext, f["data"]
            if not f.get("url"):
                continue
            try:
                with yt_dlp.YoutubeDL(_options()) as ydl:
                    return ext, ydl.urlopen(f["url"]).read().decode("utf-8", "replace")
            except Exception:
                return None  # usually rate limiting; the next track or Whisper takes over
    return None


def download_audio(url: str, job_id: str, progress, cancelled) -> Path:
    TMP.mkdir(parents=True, exist_ok=True)

    def hook(d):
        if cancelled():
            raise Cancelled
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d["status"] == "downloading" and total:
            progress(min(1.0, d.get("downloaded_bytes", 0) / total))

    opts = _options(
        # Speech needs little quality, so prefer a small audio track.
        format="ba[abr>=48][abr<=100]/ba/b",
        outtmpl=str(TMP / f"{job_id}.%(ext)s"),
        progress_hooks=[hook],
        extract_flat=False,
    )
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except yt_dlp.utils.YoutubeDLError as e:
        raise UserError(explain(e)) from e
    files = [p for p in TMP.glob(f"{job_id}.*") if p.suffix not in (".part", ".ytdl")]
    if not files:
        raise UserError("The audio could not be downloaded. Upload the video file instead.")
    return files[0]


def clean_tmp(job_id: str) -> None:
    for p in TMP.glob(f"{job_id}.*"):
        p.unlink(missing_ok=True)
