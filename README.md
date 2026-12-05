# something-clipper

Turn long videos (podcasts, streams, interviews) into captioned short clips. Costs ₹0: everything runs locally except one call to a **free OpenRouter model**.

## How it works

1. **Download** - local file, or a URL via `yt-dlp`
2. **Transcribe** - `faster-whisper` on your CPU, word-level timestamps
3. **Pick clips** - a free OpenRouter model chooses moments by transcript segment ID; times are mapped and validated locally (length, overlap, no invented timestamps), with model fallback and retries
4. **Render** - FFmpeg cuts the clip, OpenCV follows the speaker's face for a 9:16 crop, and word-by-word captions are burned in with libass

## Setup

Requires Python 3.10+ and FFmpeg (with the `ass` filter) on your PATH.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # then paste your free key from https://openrouter.ai/keys
```

## Usage

```bash
python -m clipper "https://www.youtube.com/watch?v=..."      # or a local file
python -m clipper talk.mp4 --max-clips 8 --min-len 25 --max-len 55 --whisper small
python -m clipper talk.mp4 --aspect 16:9 --no-captions
python -m clipper talk.mp4 --reuse-transcript                 # skip re-transcribing
```

Output goes to `./out`: `clips/*.mp4`, `plan.json` (why each clip was chosen), `transcript.json`.

## Free-tier notes

- Free OpenRouter models are rate limited and change often. Edit `OPENROUTER_MODELS` in `.env` (comma-separated, tried in order). See https://openrouter.ai/collections/free-models.
- Free-tier prompts may be logged by providers; don't use private footage.
- Only the transcript text is sent to OpenRouter. Video and audio stay on your machine.
- Use footage you have permission to use.

## Tests

```bash
pytest
```

## Roadmap

Webcam/screen split layouts, a local web UI, caption style presets, and a review pass that re-checks clip endings.
