import statistics
import subprocess

import cv2
import numpy as np

from . import db
from .config import binary
from .media import path_for
from .schema import Style


def tempo(path):
    result = subprocess.run([binary("ffmpeg"), "-v", "error", "-protocol_whitelist", "file,pipe",
                             "-i", str(path), "-vn", "-t", "90", "-ac", "1", "-ar", "8000",
                             "-f", "f32le", "-"], capture_output=True, timeout=30)
    samples = np.frombuffer(result.stdout, dtype="<f4")
    if len(samples) < 32000:
        return None
    power = np.sqrt(np.mean(samples[:len(samples) // 80 * 80].reshape(-1, 80) ** 2, axis=1))
    onsets = np.maximum(np.diff(power), 0)
    if np.std(onsets) < .001:
        return None
    corr = np.correlate(onsets - onsets.mean(), onsets - onsets.mean(), "full")[len(onsets)-1:]
    lag = int(np.argmax(corr[30:101])) + 30
    return round(6000 / lag) if corr[lag] / corr[0] > .2 else None


def measure(item):
    path = path_for(item)
    capture = cv2.VideoCapture(str(path))
    fps = capture.get(cv2.CAP_PROP_FPS)
    width = capture.get(cv2.CAP_PROP_FRAME_WIDTH)
    height = capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
    duration = item["duration"]
    if not capture.isOpened() or not fps or not height:
        capture.release()
        raise ValueError("OpenCV could not analyze the reference")
    boundaries = []
    sample_seconds = min(90, duration)
    method = "OpenCV sampled histogram"
    try:
        from scenedetect import SceneManager, open_video, ContentDetector
        video = open_video(str(path))
        manager = SceneManager()
        manager.add_detector(ContentDetector())
        manager.detect_scenes(video, end_time=float(sample_seconds))
        boundaries = [start.get_seconds() for start, _ in manager.get_scene_list() if start.get_seconds() > 0]
        method = "PySceneDetect ContentDetector"
    except ImportError:
        pass
    frames, light, contrast, centroids = [], [], [], []
    previous = None
    try:
        for seconds in np.arange(0, sample_seconds, .25):
            capture.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000)
            ok, frame = capture.read()
            if not ok:
                continue
            frame = cv2.resize(frame, (96, 96))
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            light.append(float(gray.mean()))
            contrast.append(float(gray.std()))
            frames.append(frame[::6, ::6].reshape(-1, 3))
            hist = cv2.calcHist([frame], [0, 1, 2], None, [4, 4, 4], [0, 256] * 3)
            cv2.normalize(hist, hist, norm_type=cv2.NORM_L1)
            if method.startswith("OpenCV") and previous is not None:
                if cv2.compareHist(previous, hist, cv2.HISTCMP_BHATTACHARYYA) > .65:
                    boundaries.append(float(seconds))
            previous = hist
            edges = cv2.Canny(gray, 60, 160)
            y, x = np.nonzero(edges)
            if x.size:
                centroids.append((float(x.mean() / 95), float(y.mean() / 95)))
    finally:
        capture.release()
    if not frames:
        raise ValueError("No frames were decoded")
    pixels = np.concatenate(frames)
    bins, counts = np.unique(pixels // 32, axis=0, return_counts=True)
    palette = ["#" + "".join(f"{int(v)*32+16:02x}" for v in bins[i][::-1])
               for i in np.argsort(counts)[-5:][::-1]]
    return {"file": item["name"], "duration": duration, "analyzed_seconds": sample_seconds,
            "scene_boundaries": boundaries, "cut_method": method,
            "average_shot": round(sample_seconds / (len(boundaries) + 1), 3),
            "cuts_per_minute": round(len(boundaries) * 60 / sample_seconds, 2),
            "palette": palette, "brightness": round(statistics.mean(light), 1),
            "contrast": round(statistics.mean(contrast), 1),
            "edge_centroid": [round(statistics.mean(axis), 3) for axis in zip(*centroids)],
            "ratio": round(width / height, 3), "estimated_bpm": tempo(path) if item["has_audio"] else None}


def analyze(name, ids, report):
    if len(set(ids)) != len(ids) or len(ids) not in (2, 3):
        raise ValueError("Select two or three distinct reference videos")
    measurements = []
    for index, key in enumerate(ids):
        item = db.get("media", key)
        if item["folder"] != "style_reference":
            raise ValueError("Select files uploaded as reference videos")
        report(10 + 75 * index / len(ids), f"Analyzing reference {index + 1}")
        measurements.append(measure(item))
    shot = statistics.mean(row["average_shot"] for row in measurements)
    ratio = statistics.median(row["ratio"] for row in measurements)
    palette = list(dict.fromkeys(color for row in measurements for color in row["palette"]))[:5]
    bpms = [row["estimated_bpm"] for row in measurements if row["estimated_bpm"]]
    return Style(name=name, ratio=min({"9:16": 9/16, "1:1": 1, "16:9": 16/9},
                                      key=lambda value: abs({"9:16": 9/16, "1:1": 1, "16:9": 16/9}[value] - ratio)),
                 target_duration=min(180, max(1, statistics.mean(row["duration"] for row in measurements))),
                 average_scene_duration=max(.5, min(120, shot)), palette=palette if len(palette)>1 else palette+["#ffffff"],
                 pace="fast" if shot < 2 else "moderate" if shot < 5 else "slow",
                 typography="Unmeasured", animation="none", measured=measurements,
                 audio={"estimated_bpm": statistics.median(bpms) if bpms else None},
                 confidence=dict(typography=None, caption_position=None, transition=None, animation=None,
                                 audio_tempo=.4 if bpms else None)).model_dump()
