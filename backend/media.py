import json
import os
import re
import subprocess
from pathlib import Path
from uuid import uuid4

from . import db
from .config import DATA, binary

TYPES = {
    **dict.fromkeys((".mp4", ".mov", ".mkv", ".webm"), "video"),
    **dict.fromkeys((".png", ".jpg", ".jpeg", ".webp"), "image"),
    **dict.fromkeys((".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac", ".opus"), "audio"),
}
PROTOCOLS = "file,pipe"


def probe(path):
    try:
        ffprobe = binary("ffprobe")
    except RuntimeError:
        result = subprocess.run([binary("ffmpeg"), "-hide_banner", "-protocol_whitelist", PROTOCOLS,
                                 "-i", str(path)], capture_output=True, text=True, timeout=25)
        details = result.stderr
        duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", details)
        streams = []
        for line in details.splitlines():
            match = re.search(r"Stream #.*: (Video|Audio): (\w+)", line)
            if match:
                stream = {"codec_type": match[1].lower(), "codec_name": match[2]}
                size = re.search(r"\b(\d{2,5})x(\d{2,5})\b", line)
                if size:
                    stream.update(width=int(size[1]), height=int(size[2]))
                streams.append(stream)
        seconds = (int(duration[1]) * 3600 + int(duration[2]) * 60 + float(duration[3])) if duration else 0
        return {"streams": streams, "format": {"duration": seconds}}
    result = subprocess.run([ffprobe, "-v", "error", "-protocol_whitelist", PROTOCOLS,
                             "-show_streams", "-show_format", "-of", "json", str(path)],
                            capture_output=True, text=True, timeout=25)
    if result.returncode:
        raise ValueError("Media could not be decoded")
    return json.loads(result.stdout)


def path_for(item):
    return DATA / item["folder"] / item["file"]


def upload(file, reference):
    suffix = Path(file.filename or "").suffix.lower()
    kind = TYPES.get(suffix)
    if not kind or (reference and kind != "video"):
        raise ValueError("Unsupported media type")
    folder = "style_reference" if reference else "audio" if kind == "audio" else "raw_footage"
    key = uuid4().hex
    target = DATA / folder / (key + suffix)
    limit = int(os.getenv("MAX_UPLOAD_MB", "250")) * 1024 * 1024
    try:
        count = 0
        with target.open("xb") as output:
            while chunk := file.file.read(1024 * 1024):
                count += len(chunk)
                if count > limit:
                    raise OverflowError("Upload exceeds the configured file size limit")
                output.write(chunk)
        metadata = probe(target)
        streams = metadata["streams"]
        if suffix == ".webm" and not reference and not any(s["codec_type"] == "video" for s in streams):
            kind = "audio"
            folder = "audio"
            audio_target = DATA / folder / target.name
            target.replace(audio_target)
            target = audio_target
        expected = "audio" if kind == "audio" else "video"
        stream = next((s for s in streams if s["codec_type"] == expected), None)
        seconds = float(metadata["format"].get("duration") or 0)
        if not stream or (kind != "image" and not (0 < seconds <= 7200)):
            raise ValueError("Invalid stream or unsupported media duration")
        if stream.get("width", 0) * stream.get("height", 0) > 3840 * 2160:
            raise ValueError("Media exceeds the maximum frame size")
        return db.put("media", {"name": Path(file.filename).name, "kind": kind, "folder": folder,
                                "file": target.name, "duration": seconds,
                                "has_audio": any(s["codec_type"] == "audio" for s in streams)}, key)
    except Exception:
        target.unlink(missing_ok=True)
        raise


def reusable_media(key, kinds):
    item = db.get("media", key)
    if item["kind"] not in kinds or item["folder"] == "style_reference":
        raise ValueError("Select compatible project media")
    return item
