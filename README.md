# something-clipper

Turn long videos (podcasts, streams, interviews, vlogs) into captioned short clips. Costs ₹0: everything runs on your CPU except one call to a **free OpenRouter model**. No graphics card needed.

## How it works

1. **Download** - local file, or a URL via `yt-dlp`
2. **Transcribe** - `faster-whisper` on your CPU, word-level timestamps
3. **Pick clips** - the video is searched in ~6-minute windows; a free OpenRouter model chooses moments by transcript segment ID. Times are mapped and validated locally, snapped to whole sentences, sponsor/intro lines are rejected, and a second model reviews the picks (`--min-score`). Moments used in earlier rounds are never repeated
4. **Look at the video** - ~8 samples/second: faces (YuNet, bundled), movement, scene cuts, mouth movement, the voice, and a divider down the middle (video call)
5. **Plan the framing** - a smooth crop path that follows the subject, or a stacked two-person layout for video calls
6. **Render** - one FFmpeg pass: crop/stack, burned-in captions, watermark. Audio is copied untouched, so it cannot drift out of sync.

### Framing

- **Follows whoever is talking** (`--focus speaker`, default). The speaker is found by matching the audio/speech to each face's mouth movement; the largest face is used when nobody talks. `--focus pair` centres two nearby faces together instead.
- **No face (action, sports)?** It holds the last face position for ~0.75 s, then follows where the movement is.
- **Scene cuts.** The window jumps with the cut instead of panning across it.
- **Video call (two windows side by side).** Detected from the divider plus a face in each window. The two windows are stacked (person A on top, B below) **only while the two are going back and forth**. When one person talks for a while, only that person is shown, full height. Who is speaking comes from the voice plus mouth movement (no GPU). Layouts last at least 3 s so it never flickers.
- **Streamer / game layout (webcam overlay).** If a small face sits in a corner and stays put while the rest of the picture changes, the clip is split: the game/screen on top, the webcam (zoomed on the face) below, so the viewer sees both what is happening and who reacts. Turn off with `--no-split`.

The per-clip decisions are saved next to each clip as `clip_XX_*.layout.json`.

## Setup

Requires Python 3.10+ and FFmpeg (with the `ass` filter) on your PATH.

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env      # then paste your free key from https://openrouter.ai/keys
```

## Usage

```bash
python -m clipper "https://www.youtube.com/watch?v=..."      # or a local file
python -m clipper talk.mp4 --max-clips 8 --min-len 25 --max-len 55 --whisper small
python -m clipper talk.mp4 --reuse-transcript                 # skip re-transcribing
```

### Watermark (default: `clipsome`)

```bash
python -m clipper talk.mp4                                    # "clipsome", top-right
python -m clipper talk.mp4 --watermark "mybrand"              # your text
python -m clipper talk.mp4 --watermark-pos bottom-left --watermark-opacity 0.5
python -m clipper talk.mp4 --no-watermark
```

Positions: `top-left top-center top-right bottom-left bottom-center bottom-right`.
To change the default for every run, set `WATERMARK_TEXT=` in `.env` (empty = no watermark).

### Captions

```bash
python -m clipper talk.mp4 --source-has-captions   # the video already has captions: don't add ours
python -m clipper talk.mp4 --caption-position top  # bottom (default), middle or top
python -m clipper talk.mp4 --no-captions
```

### Layout

```bash
python -m clipper call.mp4 --no-split              # never use the stacked two-person layout
python -m clipper talk.mp4 --aspect 16:9           # no reframing, keep landscape
```

### More clips, then clean up

When the clips are ready it asks:

```
Do you want to create more clips from this video?
  (no = delete the downloaded video and temporary files, keep only the clips) [y/N]:
```

- **y** - makes another round from the same video and transcript (no new download or transcribing). It picks *different* moments, skips the ones already used, and numbering continues (`clip_06...`). Ask as many times as you like; it stops when no suitable moments are left.
- **n** (or Enter) - deletes the downloaded video, `transcript.json`, `plan.json` and the per-clip helper files (`.ass`, `.layout.json`, `.ffmpeg.log`). **Only the `.mp4` clips stay** in `out/clips`.
- A video you gave as a file on your own computer is **never deleted**, only the copy that was downloaded from a link.
- If something fails before any clip is made, nothing is deleted, so you can retry with `--reuse-transcript`.

```bash
python -m clipper talk.mp4 --keep-files    # ask about more clips, but never delete anything
python -m clipper talk.mp4 --no-ask        # old behaviour: no questions, no deleting
```
When it is not run in an interactive terminal (for example from a script) it does not ask and keeps all files.

Before cleanup, `./out` holds `clips/*.mp4`, `plan.json` (why each clip was chosen) and `transcript.json`.

## Use it from code (for a future backend)

```python
from pathlib import Path
from clipper.config import get_settings
from clipper.pipeline import ClipSession, PipelineOptions

session = ClipSession(
    "talk.mp4",
    PipelineOptions(out_dir=Path("out"), watermark_text="mybrand"),
    get_settings(),
    progress=lambda stage, message: print(stage, message),   # download/transcribe/plan/render/done
)
session.prepare()                 # download + transcribe, once
first = session.make_clips()      # [{"path", "title", "start", "end", "duration", "score", "reason"}, ...]
more = session.make_clips()       # another round: different moments (raises NoClipsFound when none left)
session.cleanup()                 # delete everything except the finished clips
```

`run_pipeline(source, options, settings)` does `prepare()` plus one round in a single call.

## Known limits

- **Video-call detection is a heuristic** (divider + faces). It was tested on a simulated call built from sample footage, not a real recording. Tell me which app records your calls (Zoom, Meet, Riverside...) and share a short recording so it can be tuned.
- **Speaker detection uses the voice and mouth movement**, so it can be fooled by head movement, a hand over the mouth, or overlapping speech. Not yet checked on a wide range of real footage.
- **Webcam layout is a heuristic** (small, stable face in a corner). The webcam crop is a window around the face, not the exact overlay frame; a webcam that is large or in the middle is treated as a normal talking head.
- **Stacked layout supports two windows side by side** (left/right), not top/bottom or 3+ people yet.
- **Burned-in captions already in the source video cannot be removed.** Use `--source-has-captions`; `--subtitles auto` can black out detected caption bands but is experimental (it once boxed the wrong area), so it is off by default; a 16:9 to 9:16 crop also cuts the source's own text at the edges.
- **Fast action** (flips, spins) can hide the face for a while; the crop then follows movement, which is rougher than face tracking.
- Free OpenRouter models are rate limited and change often. Edit `OPENROUTER_MODELS` in `.env` (see https://openrouter.ai/collections/free-models).
- Free-tier prompts may be logged by providers; don't use private footage. Only transcript text is sent; video and audio stay on your machine.
- Use footage you have permission to use.

## Tests

```bash
pytest          # 80+ tests; the render tests are skipped if ffmpeg is missing
```

The bundled face model is YuNet (MIT, see `clipper/models/YuNet-LICENSE`).


## Updates in this version
- **Speaker-first centring** (`--focus speaker`, default): voice activity + mouth movement pick who is talking; the largest face is used when nobody is. `--focus pair` keeps the old behaviour.
- **More clips, no repeats**: the video is planned in ~6-minute windows; clip count is automatic (`--max-clips` overrides); already-used moments are removed from later rounds.
- **Cleaner clips**: sentence snapping, sponsor/intro rules, and a separate AI review pass (`REVIEW_MODELS`, `--min-score`, `--no-review`).
- **Burned-in subtitles**: optional and experimental. `--subtitles auto` detects text bands with RapidOCR (CPU) and covers them with a black box. Off by default.
- **Streamer layout**: game on top, webcam below (see Framing).
- Requirements changed: `opencv-python>=4.10,<5` (not headless), `rapidocr` and `onnxruntime`; reinstall with `pip install -r requirements.txt`.

## Complete analysis (branch `feature/complete-analysis`)
After transcribing, one AI call reads the **whole** transcript and returns what the video is about, its topics and its hook lines (saved to `out/analysis.json`, reused with `--reuse-transcript`, deleted by the cleanup). Each topic then becomes a search window (1–3 clips depending on its length), with the video summary and hooks passed to the clip picker. Centring is speaker-first (largest face when nobody talks). If analysis fails, clipping falls back to time windows; `--no-analysis` skips it.

Different models per stage, set in `.env`:
- `ANALYSIS_MODELS` – reads the whole video (pick long-context models; falls back to `OPENROUTER_MODELS`)
- `OPENROUTER_MODELS` – picks clips per topic
- `REVIEW_MODELS` – reviews them (default: the picking list reversed)

`python -m clipper models` lists the free OpenRouter models available now (longest context first) and suggests `.env` values; add `--test` (needs your key) to send each a tiny request and show which really answer. Free models change often, so run it when a run starts failing.

Limits: topic quality depends on the free model; a very long video is analysed in several passes, so its summary is less exact.

## Web app (branch `feature/web-app`)
A Flask backend (`backend/`) wraps the same `ClipSession` the command line uses, and a React + Vite + Tailwind frontend (`frontend/`) drives it. The UI takes its cues from React Bits (spotlight cards, shiny text, aurora background) and Spectrum UI (stepper, number ticker, animated switches); the components are small local implementations built with Motion, not copied code.

Run it (two terminals):

```bash
# 1) backend  (from the repo root, with your .env containing OPENROUTER_API_KEY)
pip install -r backend/requirements.txt
python -m backend.app                      # http://127.0.0.1:5000

# 2) frontend
cd frontend
npm install
npm run dev                                # http://localhost:5173  (proxies /api to :5000)
```

What it does: paste a link or upload a video, tune the settings (length, clip count, quality bar, captions, watermark, framing, layouts), watch live progress (server-sent events), preview and save clips, then **Create more** (new moments only) or **I'm done, clean up** (deletes everything but the clips). Jobs run one at a time because the work is CPU-heavy.

API: `POST /api/jobs` (JSON `{url, options}` or multipart file), `GET /api/jobs`, `GET /api/jobs/<id>`, `GET /api/jobs/<id>/events`, `POST /api/jobs/<id>/more`, `POST /api/jobs/<id>/finish`, `DELETE /api/jobs/<id>`, `GET /api/jobs/<id>/clips/<file>`, `GET /api/config`, `GET /api/models`.

Limits: no login, so keep it on your own machine (it binds to 127.0.0.1); only http(s) links and uploads are accepted (never server file paths); after a backend restart finished jobs stay viewable but "Create more" is unavailable for them; `npm run build` makes a static frontend in `frontend/dist`.

## Password, cancel and language (branch `feature/client-side`)
Set `APP_PASSWORD` in `.env` to require a sign-in. A running job can be cancelled (it stops after the current step). Choose the spoken language under Clip settings, or leave it on auto-detect. A chosen clip count may use clips below the quality bar.
