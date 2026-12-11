from uqt.guards import frame_cap, runaway


def test_cap_scales_with_text_and_respects_ceiling():
    ref14 = "He hoped there would be stew for dinner, turnips and carrots and potatoes."
    assert frame_cap(ref14, 400, per_char=2.0, floor=24) == 24 + 2 * len(ref14)
    assert frame_cap(ref14, 100, per_char=2.0, floor=24) == 100
    assert frame_cap("", 400, per_char=2.0, floor=24) == 24


def test_cap_collapses_whitespace_and_weights_cjk():
    assert frame_cap("a   b\n", 400, per_char=2.0, floor=0) == 6
    assert frame_cap("你好", 400, per_char=2.0, cjk_per_char=4.0, floor=0) == 8


def test_cap_leaves_normal_speech_room():
    # 12 frames/s; normal English ~15 chars/s needs ~0.8 frames/char, so the cap must be >= 2x that.
    text = "x" * 150
    assert frame_cap(text, 10_000, per_char=2.0, floor=24) >= 2 * 0.8 * len(text)


def test_runaway_fires_on_a_loop_only():
    loop = [5, 7] * 20
    assert runaway(loop, window=36, max_distinct=2) is True
    speech = list(range(40))
    assert runaway(speech, window=36, max_distinct=2) is False
    assert runaway(loop[:35], window=36, max_distinct=2) is False


def test_runaway_off_switches():
    loop = [5] * 50
    assert runaway(loop, window=0, max_distinct=2) is False
    assert runaway(loop, window=36, max_distinct=0) is False
