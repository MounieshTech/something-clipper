"""Slice 2 tests: Upload, FFmpeg pipeline, project history, media streaming, and ZIP export."""

import httpx


async def test_health_and_config(client: httpx.AsyncClient) -> None:
    health = await client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["ffmpeg_available"] is True

    cfg = await client.get("/api/config")
    assert cfg.status_code == 200
    assert cfg.json()["max_upload_mb"] == 500


async def test_upload_clip_pipeline_and_downloads(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    sample_mp4: bytes,
) -> None:
    est = await client.post(
        "/api/process/estimate",
        headers=auth_headers,
        json={"seconds": 60, "clip_duration": 20, "clip_count": 3},
    )
    assert est.status_code == 200
    assert est.json()["estimated_clips"] == 3

    upload = await client.post(
        "/api/jobs/upload",
        headers=auth_headers,
        files={"file": ("demo.mp4", sample_mp4, "video/mp4")},
        data={"aspect_ratio": "9:16", "clip_duration": "5", "clip_count": "1", "title": "Demo Video"},
    )
    assert upload.status_code == 201
    job_id = upload.json()["job_id"]

    job_res = await client.get(f"/api/jobs/{job_id}", headers=auth_headers)
    assert job_res.status_code == 200
    job = job_res.json()
    assert job["status"] == "completed"
    assert len(job["clips"]) == 1

    media_res = await client.get(job["clips"][0]["url"])
    assert media_res.status_code == 200
    assert media_res.headers["content-type"] == "video/mp4"

    zip_res = await client.get(f"/api/jobs/{job_id}/download-all", headers=auth_headers)
    assert zip_res.status_code == 200
    assert zip_res.headers["content-type"] == "application/zip"

    listing = await client.get("/api/jobs", headers=auth_headers)
    assert listing.status_code == 200
    assert len(listing.json()) == 1

    deleted = await client.delete(f"/api/jobs/{job_id}", headers=auth_headers)
    assert deleted.status_code == 204
