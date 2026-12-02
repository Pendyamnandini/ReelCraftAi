import os
import subprocess
import tempfile
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

workspace = tempfile.TemporaryDirectory(prefix="reelcraft-tests-")
os.environ["REELCRAFT_DATA"] = workspace.name

from backend import captions, jobs, speech
from backend.config import ROOT, binary
from backend.main import app
from backend.media import probe

client = TestClient(app)


def wait(response, expected="done"):
    assert response.status_code == 202, response.text
    key = response.json()["id"]
    for _ in range(600):
        job = client.get(f"/api/jobs/{key}").json()
        if job["state"] in ("done", "failed", "cancelled"):
            assert job["state"] == expected, job
            return job.get("result")
        time.sleep(.3)
    pytest.fail("Job timed out")


def ffmpeg(*args):
    subprocess.run([binary("ffmpeg"), "-v", "error", "-y", *map(str, args)], check=True, timeout=60)


def uploaded(path, reference=False):
    with path.open("rb") as file:
        response = client.post("/api/media", params={"reference": reference},
                               files={"file": (path.name, file)})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_validation():
    assert client.post("/api/projects", json={"name":"test", "duration":0}).status_code == 422
    assert client.post("/api/media", files={"file":("invalid.txt", b"bad")}).status_code == 422
    assert client.get("/api/projects/missing").status_code == 404
    assert client.get("/api/openapi.json").status_code == 200
    assert client.post("/api/sample", headers={"origin":"https://example.com"}).status_code == 403
    assert captions.timestamp(59.9996, True) == "00:01:00,000"


def test_reference_and_real_export(tmp_path):
    first = tmp_path / "reference1.mp4"
    second = tmp_path / "reference2.mp4"
    ffmpeg("-f","lavfi","-i","color=c=purple:s=180x320:r=30:d=1",
           "-f","lavfi","-i","color=c=yellow:s=180x320:r=30:d=1",
           "-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0","-c:v","libx264",first)
    ffmpeg("-f","lavfi","-i","color=c=blue:s=180x320:r=30:d=2","-c:v","libx264",second)
    ids = [uploaded(path, True) for path in (first, second)]
    result = wait(client.post("/api/styles/analyze",json={"name":"Test style","references":ids}))
    assert result["measured"][0]["scene_boundaries"] == pytest.approx([1],abs=.3)
    assert result["ratio"] == "9:16"
    assert result["confidence"]["typography"] is None
    saved = client.post("/api/styles", json={**result,"transition":"slide","animation":"zoom-in"}).json()
    audio = tmp_path / "audio.wav"
    ffmpeg("-f","lavfi","-i","sine=frequency=330:duration=3",audio)
    p = client.post("/api/projects",json={"name":"Integration reel","prompt":"Plant basil. Start with good soil.",
        "duration":3,"style":saved["id"],"media":[uploaded(first)],"music_media":uploaded(audio)}).json()
    key = p["id"]
    route = f"/api/projects/{key}"
    story = wait(client.post(route+"/storyboard"))
    assert story["scenes"] and story["scenes"][0]["media"]
    story["scenes"][0]["media"] = ""
    story["scenes"][0]["caption"] = "Grow your first basil plant"
    story["scenes"] = story["scenes"][:2]
    for scene in story["scenes"]:
        scene["duration"] = 1.5
    story["scenes"][1]["transition"] = "slide"
    assert client.put(route,json=story).status_code == 200
    assert client.post(route+"/render?preview=false").status_code == 409
    preview = wait(client.post(route+"/render?preview=true"))
    assert (preview["width"],preview["height"]) == (720,1280)
    assert client.post(route+"/approve").json()["approved"]
    output = wait(client.post(route+"/render?preview=false"))
    assert output["id"] in [item["id"] for item in client.get("/api/exports").json()]
    assert client.get(f"/api/exports/{output['id']}/srt").text.count("basil") >= 1
    response = client.get(f"/api/exports/{output['id']}/mp4",headers={"range":"bytes=0-255"})
    assert response.status_code == 206
    file = Path(workspace.name)/"exports"/(output["id"]+".mp4")
    metadata = probe(file)
    assert float(metadata["format"]["duration"]) == pytest.approx(3,abs=.12)
    video, audio = metadata["streams"]
    assert (video["codec_name"],video["width"],video["height"],audio["codec_name"]) == ("h264",1080,1920,"aac")
    assert client.delete(f"/api/exports/{output['id']}").status_code == 204
    assert not file.exists()


def test_sample_export():
    if os.getenv("REELCRAFT_WRITE_SAMPLE") != "1":
        pytest.skip("Set REELCRAFT_WRITE_SAMPLE=1 to rebuild the sample asset")
    from shutil import copy2
    project = client.post("/api/sample").json()
    route = "/api/projects/"+project["id"]
    client.post(route+"/approve")
    output = wait(client.post(route+"/render?preview=false"))
    for suffix in ("mp4","srt","jpg"):
        copy2(Path(workspace.name)/"exports"/(output["id"]+"."+suffix), ROOT/"exports"/("sample."+suffix))


@pytest.mark.parametrize(("ratio", "resolution"), [("1:1", (1080, 1080)), ("16:9", (1920, 1080))])
def test_export_aspect_ratio(ratio, resolution):
    project = client.post("/api/projects", json={"name":"Ratio test", "ratio":ratio, "music":False,
        "caption_style":"off", "scenes":[{"duration":1, "script":"Custom ratio", "transition":"fade"}]}).json()
    route = "/api/projects/"+project["id"]
    client.post(route+"/approve")
    result = wait(client.post(route+"/render?preview=false"))
    assert (result["width"], result["height"]) == resolution


def test_cancel_queued_render():
    from threading import Event
    release = Event()
    blocker = jobs.submit(lambda job: release.wait(15))
    try:
        project = client.post("/api/sample").json()
        response = client.post("/api/projects/"+project["id"]+"/render")
        key = response.json()["id"]
        assert client.delete("/api/jobs/"+key).json()["stage"] == "Cancelling"
    finally:
        release.set()
    wait(response, "cancelled")
    assert client.get("/api/jobs/"+blocker["id"]).json()["state"] == "done"


def test_optional_local_speech(monkeypatch):
    monkeypatch.setattr(speech, "DATA", ROOT)
    if "en_US-lessac-low" not in speech.voices() or not (ROOT/"models"/"whisper-tiny"/"model.bin").is_file():
        pytest.skip("Local test voice or model is unavailable")
    pytest.importorskip("faster_whisper")
    monkeypatch.setenv("WHISPER_MODEL", str(ROOT/"models"/"whisper-tiny"))
    voice = wait(client.post("/api/voiceover", json={
        "voice":"en_US-lessac-low", "text":"This caption was generated on your laptop."}))
    assert voice["duration"] > 1
    cues = wait(client.post("/api/captions", json={"media":voice["id"], "language":"en"}))
    assert cues[0]["words"][0]["end"] > cues[0]["words"][0]["start"]
    assert "caption" in cues[0]["text"].lower()
    event_stream = client.get("/api/jobs/missing/events")
    assert event_stream.status_code == 404
