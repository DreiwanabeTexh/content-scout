"""Command line use: uv run python -m app.cli LINK_OR_FILE"""
import argparse
import sys
import uuid
from pathlib import Path

from . import idea_file, pipeline
from .config import WHISPER_MODEL, WHISPER_MODELS, UserError


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="content-scout")
    p.add_argument("source", help="a video link, or a video/audio file")
    p.add_argument("--mode", choices=idea_file.MODES, default="both")
    p.add_argument("--niche", default="")
    p.add_argument("--length", default="")
    p.add_argument("--language", choices=idea_file.LANGUAGES, default="English")
    p.add_argument("--listen", action="store_true", help="ignore captions and transcribe the audio")
    p.add_argument("--model", choices=WHISPER_MODELS, default=WHISPER_MODEL)
    p.add_argument("--out", type=Path, default=Path("."))
    a = p.parse_args()
    file = Path(a.source)
    src = {"file": file, "filename": file.name} if file.is_file() else {"url": a.source}
    try:
        rec = pipeline.process(uuid.uuid4().hex[:12], **src, listen=a.listen, model=a.model,
                               step=lambda s: print("..", s, flush=True))
    except UserError as e:
        print(e)
        return 1
    a.out.mkdir(parents=True, exist_ok=True)
    out = a.out / idea_file.filename(rec, a.mode)
    out.write_text(idea_file.build(rec, a.mode, a.niche, a.length, a.language), encoding="utf-8")
    t = rec["transcript"]
    print(f"{rec['video']['title']} | {t['origin']} | {t['language']} | {t['words']} words\n{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
