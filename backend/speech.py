import importlib.util
import os
from functools import lru_cache
from pathlib import Path
import wave

from .config import DATA


def voices():
    if not importlib.util.find_spec("piper"):
        return []
    return [path.stem for path in sorted((DATA / "models").glob("*.onnx"))
            if path.with_suffix(".onnx.json").exists()]


@lru_cache(maxsize=3)
def load_voice(voice):
    from piper import PiperVoice
    return PiperVoice.load(str(DATA / "models" / f"{voice}.onnx"))


def synthesize(text, voice, path):
    if voice not in voices():
        raise ValueError("Install Piper and a matching ONNX voice/config in models first")
    with wave.open(str(path), "wb") as output:
        load_voice(voice).synthesize_wav(text, output)


@lru_cache(maxsize=1)
def whisper():
    model = os.getenv("WHISPER_MODEL")
    if not model or not importlib.util.find_spec("faster_whisper"):
        raise ValueError("Install Faster-Whisper and configure WHISPER_MODEL in .env")
    from faster_whisper import WhisperModel
    device = os.getenv("WHISPER_DEVICE", "cpu")
    path = Path(model)
    return WhisperModel(str(path) if path.is_dir() else model, device=device,
                        compute_type="int8" if device == "cpu" else "float16",
                        local_files_only=True, download_root=str(DATA / "models"))


def transcribe(path, language=None):
    segments, _ = whisper().transcribe(str(path), language=language, word_timestamps=True)
    return [{"start": float(segment.start), "end": float(segment.end), "text": segment.text.strip(),
             "words": [{"start": float(word.start), "end": float(word.end), "text": word.word.strip()}
                       for word in (segment.words or [])]} for segment in segments]


def wav_seconds(path):
    with wave.open(str(path), "rb") as audio:
        return audio.getnframes() / audio.getframerate()
