import math

import pytest

import monophase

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


def _m():
    return monophase.MonoPhase(4, 2)

CASES = [
    ('analyze_list', lambda: isinstance(_m().analyze([1.0] * 8, [1.0] * 8), list)),
    ('analyze_len', lambda: (_m().analyze([1.0] * 8, [1.0] * 8), len(_m().analyze([1.0] * 8, [1.0] * 8)))[1] == 2),
    ('lag_range', lambda: (_m().analyze([1.0] * 8, [1.0] * 8), abs(_m().best_lag()) <= 2)[1]),
    ('identical_lag_zero', lambda: (_m().analyze([1.0] * 8, [1.0] * 8), _m().best_lag())[1] == 0),
    ('risk_range', lambda: (_m().analyze([1.0] * 8, [1.0] * 8), 0.0 <= _m().risk() <= 1.0)[1]),
    ('risk_high', lambda: (_m().analyze([1.0] * 8, [-1.0] * 8), _m().risk())[1] >= 0.5),
    ('mono_value', lambda: abs(_m().mono([1.0, 3.0], [3.0, 1.0])[0] - 2.0) < 1e-9),
    ('corr_bounded', lambda: (_m().analyze([1.0] * 8, [-1.0] * 8), all(-1.0 - 1e-9 <= v <= 1.0 + 1e-9 for v in _m().analyze([1.0] * 8, [-1.0] * 8)))[1]),
    ('bad_block', lambda: (_m().risk(), _raises(lambda: monophase.MonoPhase(0, 2)))[1]),
    ('bad_lag', lambda: (_m().risk(), _raises(lambda: monophase.MonoPhase(4, -1)))[1]),
    ('len_mismatch', lambda: (_m().analyze([1.0] * 8, [1.0] * 8), _raises(lambda: _m().analyze([1.0] * 8, [1.0] * 4)))[1]),
    ('nan_input', lambda: (_m().analyze([1.0] * 8, [1.0] * 8), _raises(lambda: _m().analyze([float('nan')] * 8, [1.0] * 8)))[1]),
    ('empty', lambda: (_m().analyze([1.0] * 8, [1.0] * 8), _m().analyze([], []) == [])[1]),
    ('deterministic', lambda: (_m().analyze([1.0] * 8, [1.0] * 8) == _m().analyze([1.0] * 8, [1.0] * 8))),
    ('perf_1m', lambda: _under(lambda: _m().analyze([0.5] * 1000000, [0.5] * 1000000), 0.3)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
