"""Paths and settings. Everything personal lives in .env and data/, both git-ignored."""
import os
import shutil
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
# Read only from .env, never from the computer's own environment, so a key that was set up
# for another program is never spent here by surprise.
ENV = {k: (v or "").strip() for k, v in dotenv_values(ROOT / ".env").items()}

DATA = ROOT / "data"
VIDEOS = DATA / "videos"
TMP = DATA / "tmp"
MODELS = ROOT / "models"
PROMPTS = ROOT / "prompts"
WEB = ROOT / "web"

HOST = "127.0.0.1"
PORT = int(ENV.get("PORT") or 8420)
WHISPER_MODELS = ("large-v3-turbo", "small")
_model = ENV.get("WHISPER_MODEL") or WHISPER_MODELS[0]
WHISPER_MODEL = _model if _model in WHISPER_MODELS else WHISPER_MODELS[0]
THREADS = max(1, (os.cpu_count() or 4) // 2)  # real cores; more threads only slow speech recognition down


def node_path() -> str | None:
    return shutil.which("node")


class UserError(Exception):
    """A problem explained in words the user can act on."""


class Cancelled(Exception):
    pass
