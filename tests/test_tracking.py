from clipper.analysis import Face, Sample
from clipper.tracking import (
    build_targets,
    choose_target,
    crop_x_expression,
    plan_crop,
    simplify,
    smooth_path,
)

CROP_W = 600.0


def face(cx, size=120.0, score=0.95):
    return Face(cx=cx, cy=400, w=size, h=size, score=score)


def sample(t, faces=(), motion_x=None, energy=0.0, cut=False):
    return Sample(t=t, faces=list(faces), motion_x=motion_x, motion_energy=energy, cut=cut)


def test_follows_single_face():
    assert choose_target(sample(0, [face(900)]), CROP_W) == 900


def test_two_close_faces_are_centred_together_in_pair_mode():
    tgt = choose_target(sample(0, [face(800), face(1000)]), CROP_W, focus="pair")
    assert tgt == 900  # both fit inside one window


def test_two_far_faces_follow_the_bigger_one():
    tgt = choose_target(sample(0, [face(300, size=100), face(1500, size=200)]), CROP_W)
    assert tgt == 1500


def test_sticks_with_previous_person_when_sizes_are_similar():
    s = sample(0, [face(300, size=110), face(1500, size=120)])
    assert choose_target(s, CROP_W, prev=300) == 300


def test_falls_back_to_motion_without_a_face():
    assert choose_target(sample(0, motion_x=1200, energy=0.05), CROP_W) == 1200
    assert choose_target(sample(0, motion_x=1200, energy=0.001), CROP_W) is None
    assert choose_target(sample(0), CROP_W) is None


def test_region_limits_which_faces_count():
    s = sample(0, [face(300), face(1500)])
    assert choose_target(s, CROP_W, region=(960, 1920)) == 1500


def test_smooth_path_holds_through_gaps_and_stays_in_bounds():
    times = [i * 0.125 for i in range(8)]
    targets = [1000, None, None, None, 1000, None, None, 1000]
    path = smooth_path(times, targets, [False] * 8, CROP_W, 0, 1320)
    assert all(abs(x - 700) < 1 for x in path)  # centre 1000 -> left edge 700


def test_smooth_path_clamps_to_edges():
    path = smooth_path([0, 0.125], [50, 50], [False, False], CROP_W, 0, 1320)
    assert path == [0, 0]
    path = smooth_path([0, 0.125], [1900, 1900], [False, False], CROP_W, 0, 1320)
    assert path == [1320, 1320]


def test_smooth_path_ignores_tiny_wobble_but_follows_real_moves():
    times = [i * 0.125 for i in range(40)]
    wobble = [1000 + (5 if i % 2 else -5) for i in range(20)]
    moved = [1500] * 20
    path = smooth_path(times, wobble + moved, [False] * 40, CROP_W, 0, 1320)
    assert max(path[:20]) - min(path[:20]) < 1  # wobble ignored
    assert abs(path[-1] - 1200) <= 0.04 * CROP_W + 1  # within the dead zone of the target


def test_smooth_path_limits_pan_speed():
    times = [0.0, 0.125]
    path = smooth_path(times, [300, 1600], [False, False], CROP_W, 0, 1320)
    assert path[1] - path[0] <= 2.2 * CROP_W * 0.125 + 1e-6


def test_smooth_path_jumps_at_cuts_instead_of_panning():
    times = [0.0, 0.125, 0.25]
    path = smooth_path(times, [300, 1600, 1600], [False, True, False], CROP_W, 0, 1320)
    assert abs(path[1] - 1300) < 1e-6  # straight to the new subject


def test_simplify_drops_points_on_a_straight_line_but_keeps_cuts():
    times = [0, 1, 2, 3, 4, 5]
    xs = [0, 10, 20, 30, 500, 510]
    kf = simplify(times, xs, [False, False, False, False, True, False])
    assert (0, 0) in kf and (3, 30) in kf and (4, 500) in kf and (5, 510) in kf
    assert (1, 10) not in kf and (2, 20) not in kf


def test_expression_is_flat_linear_and_skips_no_ops():
    assert crop_x_expression([]) == "0"
    assert crop_x_expression([(0.0, 100.0)]) == "100.0"
    expr = crop_x_expression([(0.0, 100.0), (1.0, 100.2), (2.0, 300.0)])
    assert expr.startswith("100.0+") and "clip((t-1.000)/1.000,0,1)" in expr
    assert expr.count("clip") == 1  # the 0.2px move is dropped
    assert "if(" not in expr


def test_plan_crop_follows_a_subject_across_a_scene_cut():
    samples = [sample(i * 0.125, [face(400)]) for i in range(8)]
    samples += [sample(1.0 + i * 0.125, [face(1500)], cut=(i == 0)) for i in range(8)]
    kf = plan_crop(samples, CROP_W, 0, 1320)
    xs = [x for _, x in kf]
    assert abs(xs[0] - 100) < 1 and abs(xs[-1] - 1200) < 1
    # the jump is a step: two keyframes ~1ms apart
    assert any(abs((b[0] - a[0])) < 0.002 and abs(b[1] - a[1]) > 500 for a, b in zip(kf, kf[1:]))


def test_build_targets_uses_stickiness_across_samples():
    samples = [sample(0, [face(300, 110), face(1500, 120)]), sample(0.125, [face(300, 110), face(1500, 120)])]
    t = build_targets([sample(0, [face(300)]), *samples], CROP_W)
    assert t[1] == 300 and t[2] == 300


def test_keeps_last_face_position_briefly_before_following_motion():
    samples = [sample(0.0, [face(900)])]
    samples += [sample(0.125 * i, motion_x=300, energy=0.05) for i in range(1, 5)]   # face lost 0.1-0.5s
    samples += [sample(2.0, motion_x=300, energy=0.05)]                               # lost for 2s
    t = build_targets(samples, CROP_W)
    assert t[0] == 900
    assert t[1:5] == [None, None, None, None]  # hold (the path keeps the old position)
    assert t[5] == 300  # face gone too long: follow the movement


def test_expression_is_a_balanced_tree_not_a_long_chain():
    keyframes = [(i * 0.125, 300.0 + (10 if i % 2 else -10) * 3) for i in range(400)]
    expr = crop_x_expression(keyframes)
    depth = max_depth = 0
    for ch in expr:
        depth += ch == "("
        depth -= ch == ")"
        max_depth = max(max_depth, depth)
    assert max_depth < 30  # a flat chain of 400 terms would nest ~400 deep in FFmpeg's parser


def test_plan_crop_limits_the_number_of_keyframes():
    from clipper.tracking import MAX_KEYFRAMES

    samples = [sample(i * 0.125, [face(500 + (150 if i % 2 else -150) + i * 3)]) for i in range(800)]
    kf = plan_crop(samples, CROP_W, 0, 1320)
    assert len(kf) <= MAX_KEYFRAMES
