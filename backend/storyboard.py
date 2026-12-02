import json
import os
import re
from urllib.request import Request, urlopen

from . import db
from .media import path_for, reusable_media
from .schema import Scene


def script(prompt, count):
    topic = " ".join(prompt.split())[:500] or "The story in your footage"
    model = os.getenv("OLLAMA_MODEL")
    if model:
        request = Request(os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/") + "/api/generate",
                          data=json.dumps({"model": model, "stream": False, "format": "json",
                              "prompt": f"Write {count} short reel lines about {topic}. Return JSON with lines array."}).encode(),
                          headers={"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=45) as response:
                lines = json.loads(json.load(response)["response"])["lines"]
            if len(lines) == count and all(isinstance(line, str) and line.strip() for line in lines):
                return [line[:500] for line in lines], "ollama"
        except (OSError, ValueError, KeyError, TypeError):
            pass
        source = "template (Ollama unavailable or invalid response)"
    else:
        source = "template"
    facts = [part.strip() for part in re.split(r"[.!?\n]+", topic) if part.strip()]
    title = facts[0]
    beats = facts[1:] or [
        "Start with one concrete example you can see.",
        "Look at what changes when you try it yourself.",
        "Keep the step that made the biggest difference.",
    ]
    lines = [f"Here's a quick look at {title}."]
    for index in range(1, count):
        lines.append(beats[(index - 1) % len(beats)] if index < count - 1 else f"Save this and try it today.")
    return lines, source


def shot_starts(item, count):
    if item["kind"] != "video":
        return [0]
    duration = min(item["duration"], 60)
    try:
        from scenedetect import ContentDetector, SceneManager, open_video
        video = open_video(str(path_for(item)))
        manager = SceneManager()
        manager.add_detector(ContentDetector())
        manager.detect_scenes(video, end_time=float(duration))
        cuts = [round(start.get_seconds(), 3) for start, _ in manager.get_scene_list()]
        if len(cuts) > 1:
            return cuts
    except (ImportError, OSError, ValueError, RuntimeError):
        pass
    return [round(duration * i / count, 3) for i in range(count)]


def generate(project, report=None):
    style = db.get("style", project.style) if project.style else {}
    pace = style.get("average_scene_duration", 3.5)
    count = min(60, max(1, round(project.duration / pace)))
    text, source = script(project.prompt, count)
    if report:
        report(50, "Selecting media and creating storyboard")
    visuals = []
    for key in project.media:
        item = db.get("media", key)
        if item["kind"] in ("video", "image"):
            visuals.append(reusable_media(key, {"video", "image"}))
    starts = {item["id"]: shot_starts(item, count) for item in visuals}
    usage = {}
    scenes = []
    for index, line in enumerate(text):
        words = set(re.findall(r"\w+", line.lower()))
        found = [item for item in visuals if words.intersection(re.findall(r"\w+", item["name"].lower())[:-1])]
        choices = found or visuals
        item = choices[index % len(choices)] if choices else None
        media_id = item["id"] if item else ""
        offset = 0
        if media_id:
            slots = starts[media_id]
            offset = slots[usage.get(media_id, 0) % len(slots)]
            usage[media_id] = usage.get(media_id, 0) + 1
        scenes.append(Scene(duration=project.duration / count, caption=line, script=line,
                            media=media_id, trim=offset,
                            visual=f"Illustrate: {line}"[:500],
                            animation=style.get("animation", "zoom-in") if project.animations else "none",
                            transition=style.get("transition", "cut") if index else "cut"))
    return [scene.model_dump() for scene in scenes], source
