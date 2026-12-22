"""Runaway-decode guards for the batched server.

bestx V1 TTS (b300, j10236) found one item, a 14-word reference, that decoded to the 400-frame ceiling and came
out as "d n n n ..." (217 ASR errors). Two guards stop that:

- frame_cap: a per-request frame budget from the text length (floor + frames per char, CJK chars weighted
  higher), never above the server's max_frames. At 12 frames/s, 2 frames per Latin char allows ~6 chars/s,
  about 2.5x slower than normal English speech.
- runaway: True when the last `window` code0 tokens hold at most `max_distinct` distinct values, i.e. the
  talker is looping on one or two codes. window=0 or max_distinct=0 turns it off.

Every default can be set by env (UQT_FRAMES_PER_CHAR, UQT_CJK_FRAMES_PER_CHAR, UQT_FRAME_FLOOR,
UQT_REP_WINDOW, UQT_REP_DISTINCT).
"""
import math
import os

FRAMES_PER_CHAR = float(os.environ.get("UQT_FRAMES_PER_CHAR", "2.0"))
CJK_FRAMES_PER_CHAR = float(os.environ.get("UQT_CJK_FRAMES_PER_CHAR", "4.0"))
FRAME_FLOOR = int(os.environ.get("UQT_FRAME_FLOOR", "24"))
REP_WINDOW = int(os.environ.get("UQT_REP_WINDOW", "36"))
REP_DISTINCT = int(os.environ.get("UQT_REP_DISTINCT", "2"))


def _is_cjk(ch: str) -> bool:
    o = ord(ch)
    return (0x3040 <= o <= 0x30FF or 0x3400 <= o <= 0x4DBF or 0x4E00 <= o <= 0x9FFF
            or 0xAC00 <= o <= 0xD7AF or 0xF900 <= o <= 0xFAFF)


def frame_cap(text: str, max_frames: int, per_char: float = None, cjk_per_char: float = None,
              floor: int = None) -> int:
    per_char = FRAMES_PER_CHAR if per_char is None else per_char
    cjk_per_char = CJK_FRAMES_PER_CHAR if cjk_per_char is None else cjk_per_char
    floor = FRAME_FLOOR if floor is None else floor
    t = " ".join(text.split())
    budget = sum(cjk_per_char if _is_cjk(c) else per_char for c in t)
    return max(1, min(max_frames, floor + math.ceil(budget)))


def runaway(history, window: int = None, max_distinct: int = None) -> bool:
    window = REP_WINDOW if window is None else window
    max_distinct = REP_DISTINCT if max_distinct is None else max_distinct
    if window <= 0 or max_distinct <= 0 or len(history) < window:
        return False
    return len(set(history[-window:])) <= max_distinct


def step_slot(it: dict, row, K: int, eos: int) -> int:
    """Book one collected chunk of K code0 tokens for a slot. Returns the valid frame count k; sets it["done"]
    on EOS, the frame budget, or a runaway loop (then it["runaway"] = True)."""
    k = row.index(eos) if eos in row else K
    k = min(k, it["max_frames"] - it["frames"])
    it["frames"] += K
    hist = it.setdefault("c0h", [])
    hist.extend(row[:k])
    loop = runaway(hist)
    if k < K or it["frames"] >= it["max_frames"] or loop:
        it["done"] = True
        it["runaway"] = loop
    return k
