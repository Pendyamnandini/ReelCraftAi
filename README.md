# ReelCraft AI

ReelCraft AI is a single-user video studio that runs on your laptop. The core workflow uses React, FastAPI, SQLite, and FFmpeg. It creates original motion graphics, edits uploaded media, mixes audio, burns captions into video, and exports an H.264/AAC MP4 and an SRT sidecar. Core generation runs without a model download or paid API.

## Get the project

```sh
git clone https://github.com/Pendyamnandini/ReelCraftAi.git
cd ReelCraftAi
```

The repository includes the application source, tests, a sample storyboard, and a six-second sample [video](exports/sample.mp4) with [captions](exports/sample.srt). The setup scripts install project dependencies locally. Model files, uploaded media, personal exports, and the local database stay on your machine.

## Start on Windows

Node.js 22.12+ or 24 and Python 3.10–3.12 are recommended. The workspace build was tested with Node 24 and Python 3.10.

```powershell
.\setup.ps1
.\start.ps1
```

Once setup finishes, open [ReelCraft Studio](http://127.0.0.1:8000/). On later launches, run `.\start.ps1` directly. Stop the server with Ctrl+C. API documentation is available under [FastAPI OpenAPI docs](http://127.0.0.1:8000/api/docs).

## Start on macOS or Linux

```sh
sh setup.sh
sh start.sh
```

Open the same local address. Setup installs Python packages into `.venv` and Node packages into `frontend/node_modules`.

## FFmpeg and FFprobe

The app checks the explicit `FFMPEG` and `FFPROBE` settings in `.env`, then PATH, then the project-local `.tools` directory. If needed, it uses the FFmpeg binary included with the imageio-ffmpeg wheel. Install or provide an FFmpeg build with `libx264`, AAC, and `libass` (the ASS subtitle filter). FFprobe is recommended for structured verification and is used whenever available. The fallback inspects FFmpeg's input stream diagnostics.

For a fresh Windows installation, extract `ffmpeg.exe` and `ffprobe.exe` from a current portable Windows build into `.tools`. On macOS or Linux, use a build with the same capabilities on PATH. See the [FFmpeg downloads](https://ffmpeg.org/download.html) and [FFmpeg licensing information](https://ffmpeg.org/legal.html). The source deliverable does not redistribute the tool binaries.

## Make a reel

1. Select **Create New Reel**, or open the sample from the dashboard. Enter a topic or brief. Upload video, images, or audio as needed. You can also record narration in the browser. Select the language-specific Piper voice you installed, or choose an uploaded narration track. Set duration, aspect ratio, and captions.
2. To use a reference style, go to **Style Lab** and drop in two or three reference videos. Select **Analyze references**, inspect the measurements, and adjust the editable choices. Select **Save style** or use **JSON** to download the Master Style Sheet. Return to **Create Reel** and choose the saved style.
3. Select **Generate storyboard**. In **Storyboard**, select a scene to change its script, visual notes, asset, trim, caption, motion, and transition. Move scenes earlier or later, add a scene, or regenerate a selected scene. Select **Save draft** to persist edits.
4. In **Video Editor**, adjust caption styling and audio volume. Select **Render preview** after editing. Use the media panel and timeline to select scenes or seek in the rendered preview.
5. Select **Approve storyboard**, then **Export MP4**. The Export Library exposes the preview, thumbnail, MP4, and SRT. Use **Regenerate** to rerender the current approved project settings. Edits require a fresh approval.

The shipped sample is `storyboards/sample-project.json` and its output is `exports/sample.mp4`. It uses original procedural graphics and a synthesized background track.

## Optional local AI

Install the optional Python packages with `.\setup.ps1 -AI` on Windows or `sh setup.sh --ai` on macOS/Linux.

The English Piper Lessac Low voice and multilingual Whisper Tiny model were verified on Windows with CPU processing. Download models separately using the steps below. The browser offers English, Hindi and Telugu for transcription. English was exercised in verification.

- **Ollama**. Run a local instance, pull a model that fits your laptop, and set `OLLAMA_MODEL` to its exact installed name in `.env`. The default endpoint is `http://127.0.0.1:11434`. A missing or invalid response falls back to the built-in script generator, and the storyboard UI identifies the source. See the [Ollama generate API](https://docs.ollama.com/api/generate).
- **Piper**. Put a voice's paired `.onnx` and `.onnx.json` files under `models`. For example, run `python -m piper.download_voices en_US-lessac-medium --download-dir models` with the project interpreter. The selector lists complete local voice pairs. Review the selected voice's model card for its license. See the [Piper Python API](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/API_PYTHON.md).
- **Faster-Whisper**. Download a multilingual CTranslate2 Whisper model to `models` and set `WHISPER_MODEL` to its local directory, preferably as an absolute path. Transcription loads local files only. Set the uploaded audio as narration, select English, Hindi, or Telugu, then choose **Transcribe uploaded narration**. You can correct caption text in the editor. Defaults to CPU with int8. `WHISPER_DEVICE=cuda` requires the matching CTranslate2 GPU runtime. See the [Faster-Whisper project](https://github.com/SYSTRAN/faster-whisper).
- **Export acceleration**. `RENDER_ENCODER` defaults to `libx264`. Set an available H.264 hardware encoder if your FFmpeg build and drivers support it. Verify with a short preview before a long export.

Restart the server after changing `.env`.

## How the pipeline is organized

| Area | Files |
| --- | --- |
| REST API, uploads, validation | `backend/main.py`, `backend/media.py`, `backend/schema.py` |
| Project metadata and settings | `backend/db.py`, `backend/config.py` |
| Reference characteristics and Master Style Sheets | `backend/reference.py`, `backend/schema.py` |
| Scripts, storyboards, and source selection | `backend/storyboard.py` |
| Voiceover, transcription and caption files | `backend/speech.py`, `backend/captions.py` |
| Motion graphics, compositing, audio mixing and export | `backend/graphics.py`, `backend/render.py` |
| Job progress, SSE and cancellation | `backend/jobs.py`, `backend/main.py` |
| Dashboard and editing tools | `frontend/src` |

SQLite stores projects, style sheets, media metadata and export records. Original uploads, references, local voices and exports are stored in their respective workspace folders. Keep the database and those folders together when backing up or moving the studio. One worker serializes processing jobs. Active job state is held in memory and resets when the server restarts.

For frontend development, start the API on port 8000 and run `npm --prefix frontend run dev` in another terminal.

## Tests

Windows

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run build
```

macOS/Linux

```sh
.venv/bin/python -m pytest -q
npm --prefix frontend run build
```

Set `REELCRAFT_WRITE_SAMPLE=1` before running pytest to regenerate the checked-in sample assets. The workflow tests use a temporary database and generate their own audio and reference media. They check input validation, reference cuts and style saving, storyboard generation, approval gating, preview and final rendering, caption delivery, byte-range playback and export deletion.

Windows verification passed the production frontend build and seven automated tests, including square and landscape export, queued-render cancellation, English voiceover, and word-level transcription. A sample was also approved, exported, and played in the browser's Export Library. FFprobe verified the bundled sample at 6.000 seconds, 1080 × 1920, 30 FPS, H.264, and AAC.

## Known limitations

- FFmpeg and Pillow render the motion graphics. HyperFrames is Apache-licensed, but its renderer adds a pinned headless Chrome runtime. The tested application uses FFmpeg and has no HyperFrames integration. See the [HyperFrames engine requirements](https://github.com/heygen-com/hyperframes/blob/main/packages/engine/README.md).
- The fallback script generator uses a short-form template and the content you provide. It creates graphics from text and shapes. There is no integrated photorealistic video generation model.
- Style Lab samples up to the first 90 seconds of each reference. Cuts, palette, and luminance statistics are computed from decoded content. Beat tempo is an estimate, and the edge centroid describes frame composition approximately. Text placement, fonts, text-animation patterns, and transition types require human review. Typography notes, intro/outro notes, and audio notes are stored as guidance.
- The editor uses scene-level media, audio, and caption lanes. It renders a new preview on demand after edits. It has no freeform waveform editor or arbitrary clip layering. It keeps a session-level undo history. Optional speech timing requires a local model. Without speech timings, generated caption words are spaced approximately across each cue.
- Windows is tested. macOS and Linux startup scripts are included. Installed model support, microphone permissions, non-Latin glyph coverage, and hardware encoding depend on the host.
