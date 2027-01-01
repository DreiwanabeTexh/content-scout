"""Local web server. Run with: uv run python -m app.main"""
import logging
import re
import sys
import threading
import uuid
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import idea_file, pipeline, source, store, summary
from .config import HOST, PORT, TMP, WEB, WHISPER_MODEL, WHISPER_MODELS, Cancelled, UserError

log = logging.getLogger("uvicorn.error")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
ALLOWED = {f"{h}:{PORT}" for h in ("127.0.0.1", "localhost")}

jobs: dict[str, dict] = {}
worker = ThreadPoolExecutor(max_workers=1)  # one video at a time keeps the computer usable


@app.middleware("http")
async def only_this_app(request: Request, call_next):
    """Other websites open in the same browser must not be able to use this server."""
    origin = request.headers.get("origin")
    if request.headers.get("host") not in ALLOWED or (origin and origin.split("://")[-1] not in ALLOWED):
        return JSONResponse({"detail": "Blocked"}, 403)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


def start(work) -> dict:
    """Queue work(job) and return the job. work returns the finished video id."""
    for old in [k for k, j in jobs.items() if j["state"] in ("done", "error", "cancelled")][:-20]:
        del jobs[old]
    job = {"id": uuid.uuid4().hex[:12], "state": "waiting", "step": "", "progress": None,
           "error": "", "notice": "", "video": None, "stop": threading.Event()}
    jobs[job["id"]] = job

    def run():
        if job["stop"].is_set():
            job["state"] = "cancelled"
            return
        job["state"] = "working"
        try:
            job["video"] = work(job)
            job["state"] = "done"
        except Cancelled:
            job["state"] = "cancelled"
        except UserError as e:
            job.update(state="error", error=str(e))
        except Exception:
            log.exception("Job failed")
            job.update(state="error", error="Something unexpected went wrong. The app window shows the details.")

    worker.submit(run)
    return public(job)


def public(job: dict) -> dict:
    return {k: v for k, v in job.items() if k != "stop"}


def analyze(job: dict, summarize: bool, **given) -> str:
    def step(name):
        job.update(step=name, progress=None)

    record = pipeline.process(job["id"], step=step, progress=lambda p: job.update(progress=round(p, 3)),
                              cancelled=job["stop"].is_set, **given)
    if summarize and not record["summary"] and summary.provider():
        step("summary")
        try:
            record["summary"] = summary.summarize(record)
            store.save(record)
        except UserError as e:
            job["notice"] = str(e)  # the transcript is safe, so this is not a failure
    return record["id"]


def video(video_id: str) -> dict:
    try:
        return store.load(video_id)
    except KeyError:
        raise HTTPException(404, "That video is no longer in your history.")


class NewJob(BaseModel):
    url: str
    listen: bool = False
    model: str = WHISPER_MODEL
    summarize: bool = True


@app.get("/api/config")
def get_config():
    return {"provider": summary.provider(), "models": WHISPER_MODELS, "model": WHISPER_MODEL}


@app.post("/api/jobs")
def new_job(body: NewJob):
    model = body.model if body.model in WHISPER_MODELS else WHISPER_MODEL
    return start(lambda job: analyze(job, body.summarize, url=body.url, listen=body.listen, model=model))


@app.post("/api/upload")
async def upload(request: Request, name: str, model: str = WHISPER_MODEL, summarize: bool = True):
    model = model if model in WHISPER_MODELS else WHISPER_MODEL
    TMP.mkdir(parents=True, exist_ok=True)
    ext = re.sub(r"[^a-z0-9.]", "", Path(name).suffix.lower())[:8]
    # "upload-" keeps this file apart from job files until its job owns it.
    path = TMP / f"upload-{uuid.uuid4().hex}{ext}"
    try:
        with path.open("wb") as f:
            async for chunk in request.stream():
                f.write(chunk)
    except Exception:
        path.unlink(missing_ok=True)
        raise

    def work(job):
        try:
            return analyze(job, summarize, file=path, filename=Path(name).name, model=model)
        finally:
            path.unlink(missing_ok=True)

    return start(work)


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    if job_id not in jobs:
        raise HTTPException(404, "The app was restarted, so this job is gone. Start it again.")
    return public(jobs[job_id])


@app.delete("/api/jobs/{job_id}")
def cancel_job(job_id: str):
    if job_id in jobs:
        jobs[job_id]["stop"].set()
    return {}


@app.get("/api/videos")
def list_videos():
    return store.listing()


@app.get("/api/videos/{video_id}")
def get_video(video_id: str):
    return video(video_id)


no_thumb = set()  # videos already checked since the app started


@app.get("/api/videos/{video_id}/thumb")
def get_thumb(video_id: str):
    url = video(video_id)["video"]["url"]
    path = store.thumb(video_id)
    if not path.exists() and url and video_id not in no_thumb:
        no_thumb.add(video_id)
        if data := source.find_thumb(url):
            path.write_bytes(data)
    if not path.exists():
        raise HTTPException(404, "This video has no picture.")
    data = path.read_bytes()
    return Response(data, media_type=source.image_type(data))


@app.delete("/api/videos/{video_id}")
def delete_video(video_id: str):
    video(video_id)
    store.delete(video_id)
    return {}


@app.post("/api/videos/{video_id}/summary")
def make_summary(video_id: str):
    record = video(video_id)

    def work(job):
        job["step"] = "summary"
        record["summary"] = summary.summarize(record)
        return store.save(record)["id"]

    return start(work)


@app.get("/api/videos/{video_id}/file")
def get_file(video_id: str, mode: str = "both", niche: str = "", length: str = "", language: str = "English"):
    record = video(video_id)
    name = quote(idea_file.filename(record, mode))
    return PlainTextResponse(idea_file.build(record, mode, niche, length, language),
                             media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})


app.mount("/", StaticFiles(directory=WEB, html=True))


def main():
    for left in TMP.glob("*"):  # unfinished downloads from a run that was closed early
        left.unlink(missing_ok=True)
    url = f"http://{HOST}:{PORT}"
    print(f"\n  Content Scout is running at {url}\n  Keep this window open. Close it to stop the app.\n")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.5, webbrowser.open, [url]).start()
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
