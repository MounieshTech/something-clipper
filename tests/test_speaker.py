import random

from clipper.analysis import Face, Sample
from clipper.speaker import assign_tracks, drop_stale_speakers, energy_speech, pick_speakers, speech_mask
from clipper.tracking import build_targets, choose_target

FPS = 8.0
CROP_W = 600.0


def burst_audio(n, talking):
    """Loud while `talking(i)` is true, with some natural wobble."""
    rnd = random.Random(1)
    return [(0.6 + 0.4 * rnd.random()) if talking(i) else 0.02 for i in range(n)]


def mouth_following(audio, active, noise=0.15, seed=2):
    rnd = random.Random(seed)
    return [(a * 6.0 + rnd.random()) if active else rnd.random() * noise for a in audio]


def test_picks_the_face_whose_mouth_follows_the_voice():
    n = 80
    audio = burst_audio(n, lambda i: True)
    speech = [True] * n
    signals = {"A": mouth_following(audio, True), "B": [random.Random(9).random() * 0.5 for _ in range(n)]}
    out = pick_speakers(signals, audio, speech)
    assert out[20:] == ["A"] * 60


def test_silence_means_nobody_after_a_short_hold():
    n = 80
    audio = burst_audio(n, lambda i: i < 30)
    speech = [i < 30 for i in range(n)]
    out = pick_speakers({"A": mouth_following(audio, True)}, audio, speech)
    assert out[25] == "A"
    assert out[35] == "A"  # a short pause keeps the last speaker
    assert out[60] is None  # long silence: nobody is speaking


def test_speaker_changes_when_the_other_person_takes_over():
    n = 160
    talk_a = lambda i: i < 80  # noqa: E731
    audio = burst_audio(n, lambda i: True)
    a_sig = [(audio[i] * 6 + random.Random(i).random()) if talk_a(i) else 0.1 for i in range(n)]
    b_sig = [0.1 if talk_a(i) else (audio[i] * 6 + random.Random(i + 500).random()) for i in range(n)]
    out = pick_speakers({"A": a_sig, "B": b_sig}, audio, [True] * n)
    assert out[40] == "A" and out[140] == "B"


def test_a_short_backchannel_does_not_take_the_crop():
    """B says a quick 'yeah' (0.5 s) while A keeps talking: the speaker stays A."""
    n = 120
    audio = [0.8] * n
    a_sig = [5.0 + (i % 3) for i in range(n)]
    a_sig = [a * audio[i] * (1 + 0.5 * (i % 2)) for i, a in enumerate(a_sig)]
    b_sig = [0.1] * n
    for i in range(50, 54):  # 4 samples = 0.5 s
        b_sig[i] = 6.0
    out = pick_speakers({"A": a_sig, "B": b_sig}, audio, [True] * n)
    assert "B" not in out[40:70]


def test_no_mouth_movement_at_all_gives_no_speaker():
    n = 40
    out = pick_speakers({"A": [0.1] * n, "B": [0.1] * n}, [0.8] * n, [True] * n)
    assert set(out) == {None}


def test_only_one_moving_mouth_wins_even_without_a_clear_correlation():
    n = 40
    flat_audio = [0.8] * n  # constant loudness: correlation undefined
    out = pick_speakers({"A": [3.0, 4.0] * (n // 2), "B": [0.1] * n}, flat_audio, [True] * n)
    assert out[20] == "A"


def test_speech_mask_follows_words():
    words = [{"start": 10.0, "end": 10.5, "word": "a"}, {"start": 10.6, "end": 11.0, "word": "b"},
             {"start": 14.0, "end": 14.4, "word": "c"}]
    times = [i * 0.5 for i in range(10)]  # 0 .. 4.5 s from clip start (10 s)
    mask = speech_mask(times, words, clip_start=10.0)
    assert mask[0] and mask[1] and mask[2] and not mask[3] and mask[8] and not mask[5]


def test_energy_speech_fallback():
    audio = [1.0] * 10 + [0.01] * 10
    mask = energy_speech(audio)
    assert mask[:10] == [True] * 10 and mask[10:] == [False] * 10


def sample(t, faces, cut=False):
    return Sample(t=t, faces=faces, cut=cut)


def face(cx, size=120.0, cy=400.0):
    return Face(cx=cx, cy=cy, w=size, h=size, score=0.95)


def test_tracks_keep_the_same_person_and_start_fresh_after_a_cut():
    samples = [sample(i * 0.125, [face(400 + i * 5), face(1400 - i * 5, size=100)]) for i in range(10)]
    samples.append(sample(1.25, [face(405)], cut=True))
    count = assign_tracks(samples, 1920)
    left_ids = {s.faces[0].track for s in samples[:10]}
    right_ids = {s.faces[1].track for s in samples[:10]}
    assert len(left_ids) == 1 and len(right_ids) == 1 and left_ids != right_ids
    assert samples[10].faces[0].track not in left_ids | right_ids  # new identity after the cut
    assert count == 3


def test_speaker_is_centred_not_the_listener():
    s = sample(0, [face(400, size=200), face(1400, size=120)])  # listener on the left is bigger
    s.faces[0].track, s.faces[1].track = 0, 1
    s.speaker = 1
    assert choose_target(s, CROP_W) == 1400


def test_largest_face_when_nobody_is_speaking():
    s = sample(0, [face(400, size=120), face(1400, size=200)])
    s.faces[0].track, s.faces[1].track = 0, 1
    s.speaker = None
    assert choose_target(s, CROP_W) == 1400


def test_pair_focus_still_centres_two_close_faces():
    s = sample(0, [face(800), face(1000)])
    s.faces[0].track, s.faces[1].track = 0, 1
    s.speaker = 0
    assert choose_target(s, CROP_W, focus="pair") == 900
    assert choose_target(s, CROP_W, focus="speaker") == 800


def test_missing_speaker_face_holds_instead_of_jumping_to_the_listener():
    s = sample(0, [face(1400)])
    s.faces[0].track = 1
    s.speaker = 0  # speaker's face not detected this sample
    assert choose_target(s, CROP_W) is None
    targets = build_targets([sample(0, [face(400)]), s], CROP_W)
    assert targets[0] == 400 and targets[1] is None


def test_stale_speaker_is_dropped_so_the_visible_face_is_used():
    samples = []
    for i in range(30):
        f = [face(400)] if i < 4 else [face(1400)]
        f[0].track = 0 if i < 4 else 1
        s = sample(i * 0.125, f)
        s.speaker = 0  # still "speaking": but track 0 has not been seen since sample 3
        samples.append(s)
    drop_stale_speakers(samples)
    assert samples[3].speaker == 0 and samples[8].speaker == 0  # within a second
    assert samples[20].speaker is None
