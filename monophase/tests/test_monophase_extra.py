"""monophase 的额外领域不变量与独立参照测试（不改动题面 test_core.py）。

这里用一份**独立的朴素实现**（显式双层循环、逐段构造配对）作为第二路径，
与 ``monophase.MonoPhase`` 的累加器/分数表实现交叉核对；全部用例确定性、
无计时断言，``python -m pytest tests -q`` 会一并运行。
"""

import math
import random

import pytest

import monophase


# ---------------------------------------------------------------------------
# 独立参照实现：与被测代码不同的写法（显式配对、朴素累加）
# ---------------------------------------------------------------------------

def _naive_cosine(xs, ys):
    dot = ex = ey = 0.0
    for x, y in zip(xs, ys):
        dot += x * y
        ex += x * x
        ey += y * y
    if ex <= 0.0 and ey <= 0.0:
        return 1.0
    if ex <= 0.0 or ey <= 0.0:
        return 0.0
    c = dot / math.sqrt(ex * ey)
    return max(-1.0, min(1.0, c))


def _naive_analyze(left, right, block, max_lag):
    n = len(left)
    radius = max(0, min(max_lag, n - 1))
    order = [0] + [v for k in range(1, radius + 1) for v in (-k, k)]

    def pairs(lag):
        pl, pr = [], []
        for i in range(n):
            j = i - lag  # 与被测实现相同的位移约定：left[i] <-> right[i-lag]
            if 0 <= j < n:
                pl.append(left[i])
                pr.append(right[j])
        return pl, pr

    best_lag, best_score = 0, -math.inf
    for lag in order:
        score = _naive_cosine(*pairs(lag))
        if score > best_score:
            best_score, best_lag = score, lag

    corrs = []
    for s in range(0, n, block):
        e = min(s + block, n)
        pl, pr = [], []
        for i in range(s, e):
            j = i - best_lag
            if 0 <= j < n:
                pl.append(left[i])
                pr.append(right[j])
        corrs.append(_naive_cosine(pl, pr))
    risk = sum(c < 0.0 for c in corrs) / len(corrs) if corrs else 0.0
    return best_lag, corrs, risk


# ---------------------------------------------------------------------------
# 构造与边界
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("block,max_lag", [
    (0, 2), (-1, 2), (4, -1), (4.0, 2), (4, 2.0),
    (True, 2), (4, True), ("4", 2), (4, None),
])
def test_constructor_rejects_bad_params(block, max_lag):
    with pytest.raises(ValueError):
        monophase.MonoPhase(block, max_lag)


def test_empty_inputs():
    m = monophase.MonoPhase(4, 2)
    assert m.analyze([], []) == []
    assert m.mono([], []) == []
    assert m.best_lag() == 0
    assert m.risk() == 0.0


def test_length_mismatch_and_nan():
    m = monophase.MonoPhase(4, 2)
    with pytest.raises(ValueError):
        m.analyze([1.0] * 8, [1.0] * 4)
    with pytest.raises(ValueError):
        m.analyze([float("nan")] * 8, [1.0] * 8)
    with pytest.raises(ValueError):
        m.analyze([float("inf")] * 8, [1.0] * 8)
    with pytest.raises(ValueError):
        m.mono([1.0, 2.0], [1.0])
    with pytest.raises(ValueError):
        m.mono([float("nan"), 1.0], [1.0, 2.0])


def test_block_count_ceil_tail():
    m = monophase.MonoPhase(4, 2)
    assert len(m.analyze([1.0] * 9, [1.0] * 9)) == 3
    assert len(m.analyze([1.0] * 10, [1.0] * 10)) == 3
    assert len(m.analyze([1.0] * 4, [1.0] * 4)) == 1


def test_all_zero_and_one_silent_track():
    m = monophase.MonoPhase(4, 2)
    corrs = m.analyze([0.0] * 8, [0.0] * 8)
    assert corrs == [1.0, 1.0]
    assert m.risk() == 0.0 and m.best_lag() == 0
    corrs = m.analyze([0.0] * 8, [1.0] * 8)
    assert all(c == 0.0 for c in corrs)
    assert m.risk() == 0.0


# ---------------------------------------------------------------------------
# 位移恢复与领域约束
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("d", [1, 2, 3, 8])
def test_recover_delayed_copy_sign(d):
    n = 2000
    sig = [math.sin(i * 0.07) + 0.5 * math.sin(i * 0.021) for i in range(n)]
    m = monophase.MonoPhase(64, 8)
    delayed = [0.0] * d + sig[:n - d]      # right 相对 left 延迟 d -> lag=-d
    corrs = m.analyze(sig, delayed)
    assert m.best_lag() == -d
    assert min(corrs[1:-1]) > 0.99


@pytest.mark.parametrize("d", [1, 3, 8])
def test_recover_advanced_copy_sign(d):
    n = 2000
    sig = [math.sin(i * 0.07) + 0.5 * math.sin(i * 0.021) for i in range(n)]
    m = monophase.MonoPhase(64, 8)
    advanced = sig[d:] + [0.0] * d         # right 相对 left 前移 d -> lag=+d
    m.analyze(sig, advanced)
    assert m.best_lag() == d


def test_best_lag_is_argmax_and_results_use_it():
    random.seed(99)
    a = [random.uniform(-1, 1) for _ in range(300)]
    b = [random.uniform(-1, 1) for _ in range(300)]
    m = monophase.MonoPhase(16, 5)
    got = m.analyze(a, b)
    exp_lag, exp_corrs, _ = _naive_analyze(a, b, 16, 5)
    assert m.best_lag() == exp_lag
    assert len(got) == len(exp_corrs)
    assert all(abs(x - y) < 1e-12 for x, y in zip(got, exp_corrs))


def test_risk_counts_negative_blocks():
    m = monophase.MonoPhase(4, 2)
    # 全反相：所有位移分数同为 -1，平分时确定性保留 0 位移，两块相关均为 -1。
    m.analyze([1.0] * 8, [-1.0] * 8)
    assert m.risk() == 1.0
    # 全相同：相关均为 +1，risk 为 0。
    m.analyze([1.0] * 8, [1.0] * 8)
    assert m.risk() == 0.0
    # 记账一致性：risk 必须等于本次返回相关度序列中负值块的占比
    rng = random.Random(7)
    left = [rng.uniform(-1, 1) for _ in range(128)]
    right = [rng.uniform(-1, 1) for _ in range(128)]
    corrs = m.analyze(left, right)
    assert m.risk() == sum(c < 0.0 for c in corrs) / len(corrs)
    exp_lag, _, exp_risk = _naive_analyze(left, right, 4, 2)
    assert m.best_lag() == exp_lag
    assert abs(m.risk() - exp_risk) <= 1e-12


def test_mono_is_samplewise_average():
    m = monophase.MonoPhase(4, 2)
    assert m.mono([1.0, 3.0], [3.0, 1.0]) == [2.0, 2.0]
    data_l = [2.0, 4.0, 6.0]
    data_r = [0.0, 2.0, 4.0]
    assert m.mono(data_l, data_r) == [1.0, 3.0, 5.0]


def test_cross_instance_getter_idiom_from_shipped_cases():
    # 复刻题面用例的多实例写法：analyze 在实例 A，getter 在全新实例 B。
    a = monophase.MonoPhase(4, 2)
    a.analyze([1.0] * 8, [-1.0] * 8)
    b = monophase.MonoPhase(4, 2)
    assert b.risk() >= 0.5
    c = monophase.MonoPhase(4, 2)
    c.analyze([1.0] * 8, [1.0] * 8)
    d = monophase.MonoPhase(4, 2)
    assert d.best_lag() == 0


def test_deterministic_across_instances():
    random.seed(5)
    left = [random.uniform(-1, 1) for _ in range(64)]
    right = [random.uniform(-1, 1) for _ in range(64)]
    x = monophase.MonoPhase(8, 3).analyze(left, right)
    y = monophase.MonoPhase(8, 3).analyze(left, right)
    assert x == y


@pytest.mark.parametrize("trial", range(60))
def test_randomized_oracle_crosscheck(trial):
    rng = random.Random(1000 + trial)
    # 同时覆盖极小输入（短重叠直接累加分支）与较大输入（边缘能量快路径）。
    n = rng.choice([1, 2, 9, 40, 128, 500])
    block = rng.randint(1, 128)
    max_lag = rng.randint(0, 10)
    kind = trial % 4
    if kind == 0:
        left = [rng.uniform(-2, 2) for _ in range(n)]
        right = [rng.uniform(-2, 2) for _ in range(n)]
    elif kind == 1:
        d = rng.randint(0, min(max_lag, n - 1))
        base = [rng.uniform(-3, 3) for _ in range(n)]
        left, right = base, [0.0] * d + base[:n - d]
    elif kind == 2:
        d = rng.randint(0, min(max_lag, n - 1))
        base = [rng.uniform(-3, 3) for _ in range(n)]
        left, right = base, base[d:] + [0.0] * d
    else:
        c = rng.choice([0.5, -1.0, 2.0])
        left = [c] * n
        right = [c * rng.choice([1.0, -1.0])] * n

    m = monophase.MonoPhase(block, max_lag)
    got = m.analyze(left, right)
    exp_lag, exp_corrs, exp_risk = _naive_analyze(left, right, block, max_lag)
    assert m.best_lag() == exp_lag
    assert len(got) == len(exp_corrs)
    for g, e in zip(got, exp_corrs):
        assert abs(g - e) <= 1e-10
    assert abs(m.risk() - exp_risk) <= 1e-12
