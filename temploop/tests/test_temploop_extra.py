"""temploop 的额外领域不变量与独立参照测试（不改动题面 test_core.py）。

这里用一份**独立的朴素实现**（显式双层循环、逐样本累加）作为第二路径，
与 ``temploop.TempLoop`` 的「候选窗内点积累加器」交叉核对；全部用例
确定性、无计时断言，``python -m pytest tests -q`` 会一并运行。
"""

import math
import random

import pytest

import temploop


# ---------------------------------------------------------------------------
# 独立参照实现：与被测代码不同的写法（显式配对、朴素累加）
# ---------------------------------------------------------------------------

def _naive_similarity(xs, ys):
    dot = ex = ey = 0.0
    for x, y in zip(xs, ys):
        dot += x * y
        ex += x * x
        ey += y * y
    if ex == 0.0 and ey == 0.0:
        return 1.0
    if ex == 0.0 or ey == 0.0:
        return 0.5
    cosine = dot / math.sqrt(ex * ey)
    cosine = max(-1.0, min(1.0, cosine))
    return (cosine + 1.0) * 0.5


def _naive_score(buf, idx, window):
    n = len(buf)
    span = min(window, n - idx)
    return _naive_similarity(buf[:span], buf[idx:idx + span])


def _naive_seam(buf, idx, window):
    n = len(buf)
    span = min(window, n - idx)
    return sum(abs(a - b) for a, b in zip(buf[:span], buf[idx:idx + span])) / span


def _candidate_range(n, seg_len, window, min_gap):
    lo = min_gap
    hi = min(min_gap + window, n - seg_len + 1)
    return lo, hi


def _naive_best(buf, seg_len, window, min_gap):
    lo, hi = _candidate_range(len(buf), seg_len, window, min_gap)
    best_cut, best_score = lo, -1.0
    for cut in range(lo, hi):
        score = _naive_score(buf, cut, window)
        if score > best_score:
            best_score, best_cut = score, cut
    return best_cut


def _naive_match(a, b, window):
    n = len(a)
    radius = min(window, n - 1)
    order = [0] + [lag for k in range(1, radius + 1) for lag in (-k, k)]
    best_lag, best_score = 0, -1.0
    for lag in order:
        if lag >= 0:
            left, right = a[lag:], b[:n - lag]
        else:
            left, right = a[:n + lag], b[-lag:]
        score = _naive_similarity(left, right)
        if score > best_score:
            best_score, best_lag = score, lag
    return best_lag


# ---------------------------------------------------------------------------
# 构造参数与边界
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("window,min_gap", [
    (0, 4), (-1, 4), (1.5, 4), (16.0, 4), ("16", 4), (None, 4),
    (True, 4), (False, 4), ([16], 4),
    (16, 0), (16, -2), (16, 2.0), (16, "4"), (16, None),
    (16, True), (16, False),
])
def test_constructor_rejects_bad_params(window, min_gap):
    with pytest.raises(ValueError):
        temploop.TempLoop(window, min_gap)


def test_constructor_accepts_positive_ints():
    t = temploop.TempLoop(1, 1)
    assert t.window == 1 and t.min_gap == 1
    assert isinstance(t.best_point([0.0, 1.0], 1), int)


@pytest.mark.parametrize("seg_len", [0, -1, 8.0, "8", True, False, None])
def test_best_point_rejects_bad_seg_len(seg_len):
    t = temploop.TempLoop(16, 4)
    with pytest.raises(ValueError):
        t.best_point([0.0] * 64, seg_len)


def test_short_and_empty_buffer_raise():
    t = temploop.TempLoop(16, 4)
    with pytest.raises(ValueError):
        t.best_point([0.0] * 2, 8)
    with pytest.raises(ValueError):
        t.best_point([], 1)
    with pytest.raises(ValueError):
        t.best_point([0.0] * 64, 64)  # 候选区间在 min_gap 之前即空


@pytest.mark.parametrize("bad_idx", [64, -1, 1.0, "1", True, False, None])
def test_score_and_seam_reject_bad_index(bad_idx):
    t = temploop.TempLoop(16, 4)
    with pytest.raises(ValueError):
        t.score([0.0] * 64, bad_idx)
    with pytest.raises(ValueError):
        t.seam_error([0.0] * 64, bad_idx)


def test_score_seam_empty_buffer():
    t = temploop.TempLoop(16, 4)
    with pytest.raises(ValueError):
        t.score([], 0)
    with pytest.raises(ValueError):
        t.seam_error([], 0)


@pytest.mark.parametrize("bad", [
    [float("nan")] * 64,
    [float("inf")] * 64,
    [-float("inf")] * 64,
    [0.0] * 60 + [float("nan")] * 4,
    ["a"] * 64,
])
def test_best_point_rejects_bad_samples(bad):
    t = temploop.TempLoop(16, 4)
    with pytest.raises(ValueError):
        t.best_point(bad, 8)


def test_score_seam_match_reject_nan():
    t = temploop.TempLoop(16, 4)
    with pytest.raises(ValueError):
        t.score([float("nan")] * 8, 1)
    with pytest.raises(ValueError):
        t.seam_error([float("nan")] * 8, 1)
    with pytest.raises(ValueError):
        t.match([float("nan")] * 8, [float("nan")] * 8)


def test_match_shape_validation():
    t = temploop.TempLoop(16, 4)
    with pytest.raises(ValueError):
        t.match([0.0] * 8, [0.0] * 7)
    with pytest.raises(ValueError):
        t.match([], [])


# ---------------------------------------------------------------------------
# 与朴素参照实现的随机交叉核对
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("trial", range(60))
def test_randomized_oracle_crosscheck(trial):
    rng = random.Random(7000 + trial)
    n = rng.choice([8, 16, 32, 64, 128])
    window = rng.choice([1, 2, 3, 8, 16, 32])
    min_gap = rng.choice([1, 2, 4])
    # 取 seg_len <= n - min_gap，保证候选区间 [min_gap, hi) 非空。
    seg_len = min(rng.choice([1, 2, 8, 16]), n - min_gap)
    lo, hi = _candidate_range(n, seg_len, window, min_gap)
    assert n >= seg_len and lo < hi

    kind = trial % 5
    if kind == 0:
        buf = [rng.uniform(-1, 1) for _ in range(n)]
    elif kind == 1:
        buf = [rng.choice([0.0, 0.01, -0.7, 2.0])] * n
    elif kind == 2:
        # 在候选区间内植入精确重复段
        cut = rng.randint(lo, hi - 1)
        buf = [rng.uniform(-1, 1) for _ in range(n)]
        for k in range(min(window, n - cut)):
            buf[cut + k] = buf[k]
    elif kind == 3:
        buf = [math.sin(i * 0.37) + 0.3 * math.sin(i * 0.11 + 1.0)
               for i in range(n)]
    else:
        buf = [0.0] * n
        for _ in range(rng.randint(1, 4)):
            buf[rng.randrange(n)] = rng.uniform(-3, 3)

    t = temploop.TempLoop(window, min_gap)

    # best_point 必须等于朴素 argmax（含平分取最小下标）
    assert t.best_point(buf, seg_len) == _naive_best(
        buf, seg_len, window, min_gap)

    # score / seam_error 与独立参照逐点一致，且 score 恒在 [0,1]
    for cut in range(lo, hi):
        got_score = t.score(buf, cut)
        assert 0.0 <= got_score <= 1.0
        assert abs(got_score - _naive_score(buf, cut, window)) < 1e-12
        got_seam = t.seam_error(buf, cut)
        assert isinstance(got_seam, float) and got_seam >= 0.0
        assert abs(got_seam - _naive_seam(buf, cut, window)) < 1e-12

    # best_point 必然是候选窗内 score 的 argmax
    scores = [t.score(buf, c) for c in range(lo, hi)]
    argmax = lo + max(range(len(scores)), key=lambda i: scores[i])
    assert t.best_point(buf, seg_len) == argmax

    # match 与朴素位移搜索一致
    m = rng.choice([1, 2, 9, 64])
    a = [rng.uniform(-1, 1) for _ in range(m)]
    b = [rng.uniform(-1, 1) for _ in range(m)]
    if trial % 3 == 0 and m > 3:
        d = rng.randint(0, min(window, m - 1))
        b = [0.0] * d + a[:m - d]
    assert isinstance(t.match(a, b), int)
    assert abs(t.match(a, b)) <= window
    assert t.match(a, b) == _naive_match(a, b, window)


def test_planted_loop_recovery():
    rng = random.Random(42)
    for loop_at, window, min_gap in [(5, 16, 4), (10, 16, 4), (7, 8, 1),
                                    (12, 20, 6), (3, 4, 1)]:
        n = 200
        buf = [rng.uniform(-2, 2) for _ in range(n)]
        for k in range(window):
            if loop_at + k < n:
                buf[loop_at + k] = buf[k]
        t = temploop.TempLoop(window, min_gap)
        assert t.best_point(buf, 8) == loop_at
        assert t.score(buf, loop_at) == pytest.approx(1.0, abs=1e-12)


def test_zero_energy_conventions_and_tie_break():
    t = temploop.TempLoop(16, 4)
    # 全零：所有候选相似度同为 1，确定性保留候选窗起点 min_gap
    assert t.best_point([0.0] * 64, 8) == 4
    assert t.score([0.0] * 64, 1) == 1.0
    assert t.seam_error([0.0] * 64, 1) == 0.0
    assert t.match([0.0] * 64, [0.0] * 64) == 0
    # 单侧全零：中性相似度 0.5，且仍落在 [0,1]
    assert t.score([0.0] * 16 + [1.0] * 48, 10) == pytest.approx(0.5)


def test_deterministic_across_instances():
    rng = random.Random(5)
    buf = [rng.uniform(-1, 1) for _ in range(128)]
    a = temploop.TempLoop(8, 3)
    b = temploop.TempLoop(8, 3)
    assert a.best_point(buf, 16) == b.best_point(buf, 16)
    for idx in (0, 1, 7, 8, 64, 127):
        assert a.score(buf, idx) == b.score(buf, idx)
        assert a.seam_error(buf, idx) == b.seam_error(buf, idx)


def test_return_types_match_contract():
    t = temploop.TempLoop(16, 4)
    buf = [0.01] * 64
    assert type(t.best_point(buf, 8)) is int
    assert type(t.score(buf, 1)) is float
    assert type(t.seam_error(buf, 1)) is float
    assert type(t.match(buf, buf)) is int
