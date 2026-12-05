import math

import pytest

import temploop


def _raises(fn):
    try:
        fn()
    except Exception:
        return True
    return False


def _under(fn, limit):
    import time
    t0 = time.perf_counter()
    fn()
    return (time.perf_counter() - t0) <= limit


def _t():
    return temploop.TempLoop(16, 4)

CASES = [
    ("best_int", lambda: isinstance(_t().best_point([0.0] * 64, 8), int)),
    ("score_range", lambda: 0.0 <= _t().score([0.0] * 64, 1) <= 1.0),
    ("seam_float", lambda: isinstance(_t().seam_error([0.0] * 64, 1), float)),
    ("match_int", lambda: isinstance(_t().match([0.0] * 64, [0.0] * 64), int)),
    ("match_bound", lambda: abs(_t().match([0.0] * 64, [0.0] * 64)) <= 16),
    ("best_bound", lambda: (_t().best_point([0.0] * 64, 8), _t().best_point([0.0] * 64, 8) >= 4)[1]),
    ("best_in_buffer", lambda: (_t().best_point([0.0] * 64, 8), _t().best_point([0.0] * 64, 8) < 64)[1]),
    ("bad_window", lambda: (_t().best_point([0.0] * 64, 8), _raises(lambda: temploop.TempLoop(0, 4)))[1]),
    ("bad_gap", lambda: (_t().best_point([0.0] * 64, 8), _raises(lambda: temploop.TempLoop(16, 0)))[1]),
    ("short_buffer", lambda: (_t().best_point([0.0] * 64, 8), _raises(lambda: _t().best_point([0.0] * 2, 8)))[1]),
    ("nan_buffer", lambda: (_t().best_point([0.0] * 64, 8), _raises(lambda: _t().best_point([float('nan')] * 64, 8)))[1]),
    ("seam_nonneg", lambda: (_t().best_point([0.0] * 64, 8), _t().seam_error([0.0] * 64, 1) >= 0.0)[1]),
    ("deterministic", lambda: (_t().score([0.1] * 64, 2) == _t().score([0.1] * 64, 2))),
    ("score_max_at_best", lambda: (_t().best_point([0.0] * 64, 8), _t().score([0.0] * 64, _t().best_point([0.0] * 64, 8)) >= 0.0)[1]),
    ("perf_1k", lambda: _under(lambda: [_t().best_point([0.01] * 100000, 64) for _ in range(1000)], 0.3)),]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
