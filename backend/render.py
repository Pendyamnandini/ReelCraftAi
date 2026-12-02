import os
import subprocess
import tempfile
from pathlib import Path

from . import captions, db, speech
from .config import DATA, binary
from .graphics import card, palette_for
from .media import path_for, probe, reusable_media
from .schema import Project

FPS = 30


def dimensions(ratio, preview):
    short, long = (720, 1280) if preview else (1080, 1920)
    return {"9:16": (short, long), "1:1": (short, short), "16:9": (long, short)}[ratio]


def encode():
    encoder = os.getenv("RENDER_ENCODER", "libx264")
    options = ["-preset", "veryfast", "-crf", "18"] if encoder == "libx264" else ["-b:v", "10M"]
    return ["-c:v", encoder, *options, "-pix_fmt", "yuv420p", "-threads", "3"]


def run(args, folder, job, low, high, duration):
    job.check()
    command = [binary("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
               "-filter_threads", "2", "-filter_complex_threads", "2", "-progress", "pipe:1", *args]
    with tempfile.TemporaryFile() as errors:
        with subprocess.Popen(command, cwd=folder, stdout=subprocess.PIPE, stderr=errors,
                              text=True, encoding="utf-8", errors="replace") as process:
            job.attach(process)
            try:
                for line in process.stdout:
                    job.check()
                    if line.startswith("out_time_us=") and line.strip().split("=")[1].isdigit():
                        elapsed = int(line.strip().split("=")[1]) / 1e6
                        job.progress(low + (high-low) * min(1, elapsed/duration))
                code = process.wait()
                job.check()
                if code:
                    errors.seek(0)
                    detail = errors.read().decode("utf-8", errors="replace")
                    raise RuntimeError("FFmpeg: " + detail.strip()[-1400:])
            finally:
                if process.poll() is None:
                    process.kill()
                job.attach(None)


def scene_video(project, scene, index, folder, size, duration, palette, job):
    width, height = size
    src = reusable_media(scene.media, {"video", "image"}) if scene.media else None
    still = not src or src["kind"] == "image"
    if src:
        path = path_for(src)
    else:
        path = folder / f"card{index}.png"
        title = scene.script or scene.caption or scene.visual or project.name
        card(path, size, title, palette, index, len(project.scenes))
    args = ["-protocol_whitelist", "file,pipe"]
    if still:
        args += ["-loop", "1", "-framerate", str(FPS)]
    else:
        if scene.trim >= src["duration"]:
            raise ValueError(f"Scene {index+1} trim exceeds the source duration")
        args += ["-ss", str(scene.trim)]
    args += ["-i", str(path)]
    filters = [f"fps={FPS}", f"scale={width}:{height}:force_original_aspect_ratio=increase",
               f"crop={width}:{height}", "setsar=1"]
    animation = scene.animation if project.animations else "none"
    if animation in ("zoom-in", "zoom-out", "pan"):
        frames = max(1, round(duration * FPS))
        zoom = {"zoom-in": f"1+0.10*on/{frames}", "zoom-out": f"1.10-0.10*on/{frames}",
                "pan": "1.10"}[animation]
        x = f"(iw-iw/zoom)*on/{frames}" if animation == "pan" else "iw/2-iw/zoom/2"
        filters += [f"scale={width*2}:{height*2}",
                    f"zoompan=z='{zoom}':x='{x}':y='ih/2-ih/zoom/2':d=1:s={width}x{height}:fps={FPS}"]
    if not still:
        filters.append(f"tpad=stop_mode=clone:stop_duration={duration}")
    if scene.transition == "fade":
        filters.append("fade=t=in:st=0:d=0.23")
    if index == len(project.scenes)-1 and scene.transition == "fade":
        filters.append(f"fade=t=out:st={max(0, duration-.23)}:d=0.23")
    low, high = [24 + 46*i/len(project.scenes) for i in (index,index+1)]
    run(args + ["-vf", ",".join(filters), "-t", str(duration), "-an", *encode(), f"clip{index}.mp4"],
        folder, job, low, high, duration)


def graph_for(project, lengths, overlaps):
    graph = [f"[{i}:v]fps=30,settb=1/30,setpts=PTS-STARTPTS,format=yuv420p[v{i}]"
             for i in range(len(lengths))]
    video, offset = "v0", lengths[0]
    for i in range(1, len(lengths)):
        target = f"joined{i}"
        if overlaps[i]:
            mode = "slideleft" if project.scenes[i].transition == "slide" else "fade"
            graph.append(f"[{video}][v{i}]xfade=transition={mode}:duration={overlaps[i]}:offset={offset}[{target}]")
        else:
            graph.append(f"[{video}][v{i}]concat=n=2:v=1:a=0,settb=1/30[{target}]")
        video, offset = target, offset + lengths[i]
    graph.append(f"[{video}]ass=captions.ass,format=yuv420p[v]")
    return graph


def audio_graph(project, inputs, duration, voices, lengths, folder):
    tracks, graph = [], []
    def add(source, label, volume, offset=0, limit=None, loop=False, trim=0):
        index = sum(item == "-i" for item in inputs)
        if loop:
            inputs.extend(["-stream_loop", "-1"])
        inputs.extend(["-protocol_whitelist", "file,pipe"])
        if trim:
            inputs.extend(["-ss", str(trim)])
        inputs.extend(["-i", str(source)])
        graph.append(f"[{index}:a]aresample=48000,aformat=channel_layouts=stereo,"
                     f"atrim=duration={limit or duration},asetpts=PTS-STARTPTS,volume={volume},"
                     f"adelay={round(offset*1000)}:all=1[{label}]")
        tracks.append(f"[{label}]")
    if project.narration:
        item = reusable_media(project.narration, {"audio", "video"})
        if not item["has_audio"]:
            raise ValueError("Narration source has no audio")
        add(path_for(item), "narration", project.voice_volume)
    offset = 0
    for i, scene in enumerate(project.scenes):
        if i in voices:
            add(folder / f"voice{i}.wav", f"voice{i}", project.voice_volume, offset, lengths[i])
        if scene.media and not project.narration:
            item = reusable_media(scene.media, {"video", "image"})
            if item["has_audio"]:
                add(path_for(item), f"original{i}", .62 if not voices else .24, offset, lengths[i], trim=scene.trim)
        offset += lengths[i]
    if project.music:
        if project.music_media:
            item = reusable_media(project.music_media, {"audio", "video"})
            if not item["has_audio"]:
                raise ValueError("Music source has no audio")
            path = path_for(item)
        else:
            path = folder / "music.wav"
            import wave
            import numpy as np
            t = np.arange(48000 * 4) / 48000
            notes = sum(np.sin(2*np.pi*f*t) for f in (130.75, 196, 261.5)) / 3
            signal = notes * np.sin(np.pi*(t % 1))**2 * .22
            with wave.open(str(path), "wb") as file:
                file.setparams((1, 2, 48000, 0, "NONE", ""))
                file.writeframes((signal * 32767).astype("<i2").tobytes())
        add(path, "music", project.music_volume, loop=True)
    if tracks:
        graph.append("".join(tracks) + f"amix=inputs={len(tracks)}:normalize=0,alimiter=limit=.95,"
                     f"apad,atrim=duration={duration}[a]")
    else:
        graph.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={duration}[a]")
    return graph


def render(project_data, preview, job, key):
    project = Project.model_validate(project_data)
    size = dimensions(project.ratio, preview)
    lengths = [round(scene.duration*FPS)/FPS for scene in project.scenes]
    duration = round(sum(lengths)*FPS)/FPS
    overlaps = [0] + [.3 if s.transition in ("slide", "crossfade") else 0 for s in project.scenes[1:]]
    style = db.get("style", project.style) if project.style else {}
    with tempfile.TemporaryDirectory(prefix="reel-", dir=DATA / "exports") as temp:
        folder = Path(temp)
        voices = {}
        narration_cues = project_data.get("transcript", [])
        if project.voice and not project.narration:
            job.report(5, "Generating voiceover")
            for index, scene in enumerate(project.scenes):
                job.check()
                if scene.script.strip():
                    path = folder / f"voice{index}.wav"
                    speech.synthesize(scene.script, project.voice, path)
                    voices[index] = speech.wav_seconds(path)
                    if voices[index] > scene.duration + .08:
                        raise ValueError(f"Voiceover exceeds scene {index+1}. Extend the scene or shorten its script.")
        job.report(18, "Preparing timed captions")
        cues = captions.cues_for(project, narration_cues, voices)
        captions.export(cues, project, size, folder)
        job.report(24, "Rendering scene animations")
        for i, scene in enumerate(project.scenes):
            extension = overlaps[i+1] if i+1<len(overlaps) else 0
            scene_video(project, scene, i, folder, size, lengths[i] + extension, palette_for(style), job)
        job.report(70, "Rendering preview" if preview else "Rendering final MP4")
        args = [part for i in range(len(lengths)) for part in ("-i", f"clip{i}.mp4")]
        graph = graph_for(project, lengths, overlaps)
        graph.extend(audio_graph(project, args, duration, voices, lengths, folder))
        run(args + ["-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]", "-t", str(duration),
                    *encode(), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "video.mp4"],
            folder, job, 70, 95, duration)
        job.report(96, "Validating export")
        info = probe(folder / "video.mp4")
        video = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
        audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), {})
        if (video.get("codec_name"), video.get("width"), video.get("height"), audio.get("codec_name")) != ("h264", *size, "aac"):
            raise RuntimeError("Export stream validation failed")
        if abs(float(info["format"]["duration"]) - duration) > .12:
            raise RuntimeError("Export duration validation failed")
        run(["-ss", "0.25", "-i", "video.mp4", "-frames:v", "1", "-vf", "scale=360:-2", "thumb.jpg"],
            folder, job, 96, 99, duration)
        job.check()
        for name, suffix in [("video.mp4", ".mp4"), ("thumb.jpg", ".jpg"), ("captions.srt", ".srt")]:
            (folder / name).replace(DATA / "exports" / (key + suffix))
    return db.put("export", {"name": project.name, "project": project_data["id"], "preview": preview,
                             "duration": duration, "width": size[0], "height": size[1]}, key)
