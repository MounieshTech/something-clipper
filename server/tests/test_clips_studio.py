"""Slice 3 & 4 tests: Per-clip editor endpoints, BYOK settings, and Studio titles."""

import httpx


async def test_clip_editor_endpoints(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    sample_mp4: bytes,
) -> None:
    upload = await client.post(
        "/api/jobs/upload",
        headers=auth_headers,
        files={"file": ("edit_test.mp4", sample_mp4, "video/mp4")},
        data={"aspect_ratio": "9:16", "clip_duration": "5", "clip_count": "1"},
    )
    job_id = upload.json()["job_id"]

    tr = await client.get(f"/api/clips/{job_id}/1/transcript", headers=auth_headers)
    assert tr.status_code == 200
    assert len(tr.json()["words"]) > 0

    sc = await client.get(f"/api/clips/{job_id}/1/scenes", headers=auth_headers)
    assert sc.status_code == 200

    edl = await client.get(f"/api/clips/{job_id}/1/edl", headers=auth_headers)
    assert edl.status_code == 200
    assert edl.json()["version"] == 1

    rerender = await client.post(
        f"/api/clips/{job_id}/1/rerender",
        headers=auth_headers,
        json={"start_seconds": 0.5, "end_seconds": 4.5},
    )
    assert rerender.status_code == 200
    assert rerender.json()["duration_seconds"] == 4.0

    reframe = await client.post(
        f"/api/clips/{job_id}/1/reframe",
        headers=auth_headers,
        json={"aspect_ratio": "1:1", "framing_mode": "blur-bg", "crop_x_ratio": 0.5},
    )
    assert reframe.status_code == 200
    assert reframe.json()["aspect_ratio"] == "1:1"
    assert reframe.json()["framing_mode"] == "blur-bg"

    sub = await client.post(
        f"/api/clips/{job_id}/1/subtitle",
        headers=auth_headers,
        json={"style": "pills", "text_override": "Hello creator shorts world"},
    )
    assert sub.status_code == 200
    assert sub.json()["has_subtitles"] is True

    hook = await client.post(
        f"/api/clips/{job_id}/1/hook",
        headers=auth_headers,
        json={"hook_text": "Watch how this works"},
    )
    assert hook.status_code == 200
    assert hook.json()["hook_text"] == "Watch how this works"

    sub_del = await client.delete(f"/api/clips/{job_id}/1/subtitle", headers=auth_headers)
    assert sub_del.status_code == 200
    assert sub_del.json()["has_subtitles"] is False


async def test_settings_keys_and_studio_titles(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    put_res = await client.put(
        "/api/settings/keys",
        headers=auth_headers,
        json={"gemini_api_key": "AIzaSyExampleKey123456"},
    )
    assert put_res.status_code == 200
    assert put_res.json()["has_gemini_key"] is True
    assert put_res.json()["gemini_key_preview"] == "AIza••••3456"

    get_res = await client.get("/api/settings/keys", headers=auth_headers)
    assert get_res.status_code == 200
    assert get_res.json()["has_gemini_key"] is True

    studio = await client.post(
        "/api/studio/titles",
        headers=auth_headers,
        json={"topic": "AI Video Clipping", "tone": "bold"},
    )
    assert studio.status_code == 200
    assert len(studio.json()["titles"]) == 5
    assert studio.json()["source"] == "heuristic"
