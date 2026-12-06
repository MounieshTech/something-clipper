"""`python -m clipper models`: list the free OpenRouter models available right now, and
optionally test which ones actually answer. Free models come and go, so check before a run."""

from __future__ import annotations

import argparse
import sys
import time

import httpx

from clipper.config import get_settings

MODELS_URL = "https://openrouter.ai/api/v1/models"
TEST_PROMPT = 'Reply with only this JSON and nothing else: {"ok": true}'


def is_free(model: dict) -> bool:
    pricing = model.get("pricing") or {}
    try:
        zero = float(pricing.get("prompt", 1)) == 0 and float(pricing.get("completion", 1)) == 0
    except (TypeError, ValueError):
        zero = False
    return zero or str(model.get("id", "")).endswith(":free")


def free_models(models: list[dict]) -> list[dict]:
    """Free text models, longest context first (long context suits the whole-video analysis)."""
    out = []
    for m in models:
        arch = m.get("architecture") or {}
        outputs = arch.get("output_modalities") or ["text"]
        if is_free(m) and "text" in outputs and "-image" not in str(m.get("id", "")):
            out.append({"id": m["id"], "context": int(m.get("context_length") or 0), "name": m.get("name", "")})
    return sorted(out, key=lambda m: m["context"], reverse=True)


def fetch_models(timeout: float = 30.0) -> list[dict]:
    resp = httpx.get(MODELS_URL, timeout=timeout)
    resp.raise_for_status()
    return resp.json().get("data", [])


def test_model(settings, model_id: str, timeout: float = 60.0) -> tuple[bool, float, str]:
    """(worked, seconds, note): one tiny request that must come back as JSON."""
    from clipper.planner import PlannerError, call_openrouter, extract_json

    start = time.time()
    try:
        reply = call_openrouter(settings, model_id, [{"role": "user", "content": TEST_PROMPT}], timeout=timeout)
        extract_json(reply)
        return True, time.time() - start, "ok"
    except (PlannerError, httpx.HTTPError) as exc:
        return False, time.time() - start, str(exc)[:80]


def models_main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="clipper models", description="List the free OpenRouter models.")
    p.add_argument("--test", action="store_true", help="Send a tiny request to each (needs OPENROUTER_API_KEY)")
    p.add_argument("--limit", type=int, default=15, help="How many models to list/test (default 15)")
    args = p.parse_args(argv)

    try:
        found = free_models(fetch_models())
    except (httpx.HTTPError, ValueError) as exc:
        print(f"Could not fetch the model list: {exc}", file=sys.stderr)
        return 1
    if not found:
        print("No free models are listed right now.")
        return 1

    settings = get_settings()
    shown = found[: args.limit]
    working: list[str] = []
    if args.test and not settings.api_key:
        print("--test needs OPENROUTER_API_KEY (see .env.example); listing without testing.\n", file=sys.stderr)
        args.test = False

    print(f"{len(found)} free model(s) right now (showing {len(shown)}, longest context first):\n")
    for m in shown:
        line = f"  {m['id']:<58} {m['context'] // 1000:>5}k context"
        if args.test:
            ok, secs, note = test_model(settings, m["id"])
            line += f"   {'OK  ' if ok else 'FAIL'} {secs:4.1f}s" + ("" if ok else f"  {note}")
            if ok:
                working.append(m["id"])
        print(line)

    print("\nSet these in .env (comma-separated, tried in order):")
    pool = working or [m["id"] for m in shown]
    print("  OPENROUTER_MODELS=" + ",".join(pool[:3]) + "      # picks the clips")
    print("  REVIEW_MODELS=" + ",".join(list(reversed(pool))[:2]) + "      # reviews them (a different model)")
    big = [m["id"] for m in shown if m["id"] in pool][:2]
    print("  ANALYSIS_MODELS=" + ",".join(big) + "      # reads the whole video (long context)")
    return 0
