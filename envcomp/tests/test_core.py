import math

import pytest

import envcomp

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


def _e():
    return envcomp.EnvComp(0.01, 0.1, 3, 4.0)

CASES = [
    ('push_list', lambda: isinstance(_e().push([1.0, 2.0]), list)),
    ('push_len', lambda: len(_e().push([1.0, 2.0, 3.0])) == 3),
    ('gain_le_one', lambda: (_e().push([0.5] * 50), _e().gain() <= 1.0)[1]),
    ('gain_positive', lambda: (_e().push([0.5] * 50), _e().gain())[1] > 0.0),
    ('output_scaled', lambda: (_e().push([0.5] * 10), all(abs(o - 0.5 * _e().gain()) < 1e-9 for o in _e().push([0.5] * 10)))[1]),
    ('hold_left_int', lambda: (_e().push([1.0] * 5), isinstance(_e().hold_left(), int))[1]),
    ('reduced_nonneg', lambda: (_e().push([1.0] * 100), _e().reduced())[1] >= 0.0),
    ('loud_compressed', lambda: (_e().push([5.0] * 200), _e().gain())[1] < 1.0),
    ('bad_attack', lambda: (_e().value(), _raises(lambda: envcomp.EnvComp(0.0, 0.1, 3, 4.0)))[1]),
    ('bad_order', lambda: (_e().value(), _raises(lambda: envcomp.EnvComp(0.5, 0.1, 3, 4.0)))[1]),
    ('bad_hold', lambda: (_e().value(), _raises(lambda: envcomp.EnvComp(0.01, 0.1, -1, 4.0)))[1]),
    ('bad_ratio', lambda: (_e().value(), _raises(lambda: envcomp.EnvComp(0.01, 0.1, 3, 0.5)))[1]),
    ('nan_input', lambda: (_e().push([1.0]), _raises(lambda: _e().push([float('nan')])))[1]),
    ('empty_block', lambda: (_e().push([1.0]), _e().push([]) == [])[1]),
    ('perf_1m', lambda: _under(lambda: _e().push([0.5] * 1000000), 0.3)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
