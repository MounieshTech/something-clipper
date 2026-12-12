import httpx

from backend import cloud


def test_save_uploads_file_then_row(tmp_path, monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "k")
    calls = []

    def post(url, **kwargs):
        calls.append(url)
        return httpx.Response(200, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    clip = tmp_path / "clip_01_a.mp4"
    clip.write_bytes(b"video")
    cloud.save_clip(clip, "job1", {"title": "A"})
    assert calls == ["https://x.supabase.co/storage/v1/object/clips/job1/clip_01_a.mp4",
                     "https://x.supabase.co/rest/v1/saved_clips?on_conflict=path"]
