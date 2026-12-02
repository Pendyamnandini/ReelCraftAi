import os
import shutil
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DATA = Path(os.getenv("REELCRAFT_DATA", str(ROOT))).resolve()
for folder in ("raw_footage", "style_reference", "audio", "exports", "models"):
    (DATA / folder).mkdir(parents=True, exist_ok=True)


def binary(name):
    found = os.getenv(name.upper()) or shutil.which(name)
    if found:
        return found
    portable = ROOT / ".tools" / (name + (".exe" if os.name == "nt" else ""))
    if portable.is_file():
        return str(portable)
    if name == "ffmpeg":
        try:
            from imageio_ffmpeg import get_ffmpeg_exe
            return get_ffmpeg_exe()
        except (ImportError, RuntimeError):
            pass
    raise RuntimeError(f"{name} is missing. See the setup instructions in README.md.")
