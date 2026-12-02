import asyncio
import importlib.util
import json
import os
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field

from . import db, jobs, media, reference, render, speech, storyboard
from .config import DATA, ROOT, binary
from .schema import Project, Scene, Style

app = FastAPI(title="ReelCraft AI", version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def local_requests(request: Request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).hostname not in ("127.0.0.1", "localhost"):
            return JSONResponse({"detail": "Open the studio from its local address"}, status_code=403)
    if request.url.path == "/api/media":
        size = request.headers.get("content-length", "")
        if size.isdigit() and int(size) > (int(os.getenv("MAX_UPLOAD_MB", "250")) + 1) * 1024 * 1024:
            return JSONResponse({"detail": "Upload exceeds the configured file size limit"}, status_code=413)
    return await call_next(request)


@app.exception_handler(KeyError)
async def not_found(request: Request, error: KeyError):
    return JSONResponse({"detail": str(error.args[0])}, status_code=404)


@app.exception_handler(ValueError)
async def invalid(request: Request, error: ValueError):
    return JSONResponse({"detail": str(error)}, status_code=422)


@app.exception_handler(RuntimeError)
async def dependency_error(request: Request, error: RuntimeError):
    return JSONResponse({"detail": str(error)}, status_code=503)


@app.exception_handler(OverflowError)
async def too_large(request: Request, error: OverflowError):
    return JSONResponse({"detail": str(error)}, status_code=413)


@app.get("/api/health")
def health():
    available = {}
    for name in ("ffmpeg", "ffprobe"):
        try:
            binary(name)
            available[name] = True
        except RuntimeError:
            available[name] = False
    return {**available, "voices": speech.voices(), "ollama": bool(os.getenv("OLLAMA_MODEL")),
            "whisper": bool(os.getenv("WHISPER_MODEL") and importlib.util.find_spec("faster_whisper")),
            "scenedetect": bool(importlib.util.find_spec("scenedetect"))}


@app.get("/api/templates")
def templates():
    return json.loads((ROOT / "templates" / "presets.json").read_text(encoding="utf-8"))


@app.post("/api/media", status_code=201)
def upload(file: UploadFile = File(...), reference: bool = False):
    return media.upload(file, reference)


@app.get("/api/media/{key}")
def media_file(key: str):
    item = db.get("media", key)
    return FileResponse(media.path_for(item))


@app.get("/api/media/{key}/info")
def media_info(key: str):
    return db.get("media", key)


@app.get("/api/projects")
def projects():
    return db.all_of("project")


@app.post("/api/projects", status_code=201)
def create_project(project: Project):
    return db.put("project", {**project.model_dump(), "approved": False})


@app.get("/api/projects/{key}")
def project_detail(key: str):
    return db.get("project", key)


@app.put("/api/projects/{key}")
def update_project(key: str, project: Project):
    old = db.get("project", key)
    data = project.model_dump()
    unchanged = all(old.get(k) == v for k, v in data.items())
    if unchanged:
        return old
    if old.get("narration") == project.narration:
        data["transcript"] = old.get("transcript", [])
    return db.put("project", {**data, "approved": False}, key)


@app.delete("/api/projects/{key}", status_code=204)
def delete_project(key: str):
    db.get("project", key)
    if any(item.get("project") == key for item in db.all_of("export")):
        raise HTTPException(409, "Delete this project's exports before deleting the project")
    db.delete("project", key)


class ScriptInput(BaseModel):
    prompt: str = Field(max_length=4000)
    scenes: int = Field(default=4, ge=1, le=60)


@app.post("/api/script")
def generate_script(body: ScriptInput):
    lines, source = storyboard.script(body.prompt, body.scenes)
    return {"lines": lines, "source": source}


@app.post("/api/projects/{key}/storyboard", status_code=202)
def generate_storyboard(key: str):
    stored = db.get("project", key)
    def work(job):
        job.report(10, "Generating script")
        scenes, source = storyboard.generate(Project.model_validate(stored), job.report)
        job.report(85, "Creating storyboard")
        return {**stored, "scenes": scenes, "source": source, "approved": False}
    return jobs.submit(work)


@app.post("/api/projects/{key}/scenes/{index}/regenerate")
def regenerate_scene(key: str, index: int):
    project = Project.model_validate(db.get("project", key))
    if not 0 <= index < len(project.scenes):
        raise KeyError("Scene not found")
    scene = project.scenes[index]
    lines, source = storyboard.script(f"{project.prompt}\n{scene.visual}", 3)
    line = lines[1]
    return {**scene.model_dump(), "script": line, "caption": line, "source": source}


@app.post("/api/projects/{key}/approve")
def approve(key: str):
    data = db.get("project", key)
    if not data["scenes"]:
        raise ValueError("Add a scene before approving")
    return db.put("project", {**data, "approved": True}, key)


class SpeechInput(BaseModel):
    media: str
    language: Literal["en", "hi", "te"] | None = None


class Word(BaseModel):
    start: float = Field(ge=0, le=7200)
    end: float = Field(ge=0, le=7200)
    text: str = Field(max_length=200)


class Cue(Word):
    text: str = Field(max_length=1000)
    words: list[Word] = Field(default_factory=list, max_length=300)


@app.post("/api/captions", status_code=202)
def generate_captions(body: SpeechInput):
    source = media.reusable_media(body.media, {"video", "audio"})
    if not source["has_audio"]:
        raise ValueError("Selected media has no audio")
    def work(job):
        job.report(10, "Transcribing audio locally")
        return speech.transcribe(media.path_for(source), body.language)
    return jobs.submit(work)


@app.put("/api/projects/{key}/transcript")
def save_transcript(key: str, cues: list[Cue]):
    data = db.get("project", key)
    if len(cues) > 2000 or any(c.end <= c.start for c in cues):
        raise ValueError("Invalid caption timings")
    values = [cue.model_dump() for cue in cues]
    if data.get("transcript", []) == values:
        return data
    return db.put("project", {**data, "transcript": values, "approved": False}, key)


class VoiceInput(BaseModel):
    voice: str
    text: str = Field(min_length=1, max_length=4000)


@app.post("/api/voiceover", status_code=202)
def make_voice(body: VoiceInput):
    def work(job):
        job.report(10, "Generating voiceover")
        path = DATA / "audio" / (job.id + ".wav")
        try:
            speech.synthesize(body.text, body.voice, path)
            job.check()
            return db.put("media", {"name": "Generated voiceover.wav", "kind": "audio", "folder": "audio",
                                    "file": path.name, "duration": speech.wav_seconds(path), "has_audio": True}, job.id)
        except Exception:
            path.unlink(missing_ok=True)
            raise
    return jobs.submit(work)


@app.get("/api/styles")
def styles():
    return db.all_of("style")


@app.post("/api/styles", status_code=201)
def create_style(style: Style):
    return db.put("style", style.model_dump())


@app.put("/api/styles/{key}")
def edit_style(key: str, style: Style):
    db.get("style", key)
    return db.put("style", style.model_dump(), key)


@app.delete("/api/styles/{key}", status_code=204)
def delete_style(key: str):
    db.get("style", key)
    if any(project.get("style") == key for project in db.all_of("project")):
        raise HTTPException(409, "Remove this style from projects that use it first")
    db.delete("style", key)


class AnalysisInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    references: list[str] = Field(min_length=2, max_length=3)


@app.post("/api/styles/analyze", status_code=202)
def analyze_style(body: AnalysisInput):
    return jobs.submit(lambda job: reference.analyze(body.name, body.references, job.report))


def queue_render(data, preview):
    if not data["scenes"]:
        raise ValueError("Generate a storyboard first")
    if not preview and not data.get("approved"):
        raise HTTPException(409, "Approve the storyboard before final rendering")
    return jobs.submit(lambda job: render.render(data, preview, job, job.id))


@app.post("/api/projects/{key}/render", status_code=202)
def render_project(key: str, preview: bool = True):
    return queue_render(db.get("project", key), preview)


@app.get("/api/jobs/{key}")
def status(key: str):
    return jobs.jobs[key].snapshot()


@app.delete("/api/jobs/{key}")
def cancel(key: str):
    job = jobs.jobs[key]
    job.cancel()
    return job.snapshot()


@app.get("/api/jobs/{key}/events")
async def events(key: str, request: Request):
    job = jobs.jobs[key]
    async def stream():
        last = None
        while not await request.is_disconnected():
            current = job.snapshot()
            if current != last:
                yield f"data: {json.dumps(current)}\n\n"
                last = current
            if current["state"] in ("done", "failed", "cancelled"):
                return
            await asyncio.sleep(.25)
    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/exports")
def exports():
    items = [item for item in db.all_of("export") if not item["preview"]]
    sample = ROOT / "exports" / "sample.mp4"
    if sample.exists():
        items.append({"id": "sample", "name": "The art of slowing down", "duration": 6,
                      "width": 1080, "height": 1920, "updated": "2026-12-02T00:00:00Z"})
    return items


@app.get("/api/exports/{key}/{extension}")
def export_file(key: str, extension: Literal["mp4", "jpg", "srt"], download: bool = False):
    if key == "sample":
        path = ROOT / "exports" / f"sample.{extension}"
    else:
        db.get("export", key)
        path = DATA / "exports" / (key + "." + extension)
    if not path.is_file():
        raise KeyError("Export file not found")
    return FileResponse(path, filename=path.name if download else None)


@app.delete("/api/exports/{key}", status_code=204)
def delete_export(key: str):
    db.get("export", key)
    for suffix in ("mp4", "jpg", "srt"):
        (DATA / "exports" / f"{key}.{suffix}").unlink(missing_ok=True)
    db.delete("export", key)


@app.post("/api/exports/{key}/regenerate", status_code=202)
def regenerate_export(key: str):
    item = db.get("export", key)
    return queue_render(db.get("project", item["project"]), item["preview"])


@app.post("/api/sample", status_code=201)
def create_sample():
    project = Project.model_validate(json.loads((ROOT/"storyboards"/"sample-project.json").read_text(encoding="utf-8")))
    return db.put("project", {**project.model_dump(), "approved": False})


frontend = ROOT / "frontend" / "dist"
if frontend.exists():
    app.mount("/", StaticFiles(directory=frontend, html=True), name="studio")
