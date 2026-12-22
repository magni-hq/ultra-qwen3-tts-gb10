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


# ---- step_slot: the per-slot bookkeeping batch_engine.collect runs for every chunk
import ast
import pathlib

from uqt.guards import step_slot

EOS = 2150


def _slot(max_frames):
    return {"frames": 0, "max_frames": max_frames, "done": False}


def test_step_slot_eos_ends_with_valid_prefix():
    it = _slot(400)
    assert step_slot(it, [11, 12, EOS, 0], 4, EOS) == 2
    assert it["done"] is True and it["runaway"] is False and it["c0h"] == [11, 12]


def test_step_slot_budget_ends_at_cap():
    it = _slot(6)
    assert step_slot(it, [1, 2, 3, 4], 4, EOS) == 4 and it["done"] is False
    assert step_slot(it, [5, 6, 7, 8], 4, EOS) == 2 and it["done"] is True


def test_step_slot_loop_stops_before_cap():
    it = _slot(400)
    n = 0
    while not it["done"]:
        step_slot(it, [7, 9, 7, 9], 4, EOS)
        n += 1
    assert it["runaway"] is True and it["frames"] == 36 and n == 9


def test_step_slot_normal_codes_keep_going():
    it = _slot(400)
    for i in range(20):
        step_slot(it, [4 * i, 4 * i + 1, 4 * i + 2, 4 * i + 3], 4, EOS)
    assert it["done"] is False and it["frames"] == 80



def test_step_slot_loop_after_normal_speech_stops_36_frames_in():
    it = _slot(400)
    for i in range(10):
        step_slot(it, [4 * i, 4 * i + 1, 4 * i + 2, 4 * i + 3], 4, EOS)
    n = 0
    while not it["done"]:
        step_slot(it, [7, 9, 7, 9], 4, EOS)
        n += 1
    assert it["runaway"] is True and it["frames"] == 76 and n == 9


def test_cap_weights_hangul_as_cjk():
    assert frame_cap("\uc548\ub155", 400, per_char=2.0, cjk_per_char=4.0, floor=0) == 8

# ---- wiring: every served admit path caps by text, and collect books through step_slot
SRC = pathlib.Path(__file__).resolve().parent.parent / "uqt"


def _admit_caps(path):
    tree = ast.parse((SRC / path).read_text())
    caps = []
    for n in ast.walk(tree):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "append"
                and isinstance(n.func.value, ast.Name) and n.func.value.id == "batch"
                and n.args and isinstance(n.args[0], ast.Tuple) and len(n.args[0].elts) == 4):
            caps.append(ast.unparse(n.args[0].elts[2]))
    return caps


def test_served_admit_paths_use_frame_cap():
    # selfwarm (fixed warm-up prompts) is the only uncapped admit
    assert sorted(_admit_caps("engine_proc.py")) == sorted(["guards.frame_cap(req['input'], max_frames)", "max_frames"])
    assert _admit_caps("server.py") == ['guards.frame_cap(req[\'text\'], self.max_frames)']


def test_collect_books_through_step_slot():
    tree = ast.parse((SRC / "batch_engine.py").read_text())
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "collect")
    calls = [ast.unparse(c.func) for c in ast.walk(fn) if isinstance(c, ast.Call)]
    assert "guards.step_slot" in calls
