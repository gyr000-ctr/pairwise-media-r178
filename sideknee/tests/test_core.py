import math

import pytest

import sideknee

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


def _s():
    return sideknee.SideKnee(0.5, 4.0, 0.1, 0.2)

CASES = [
    ('push_list', lambda: isinstance(_s().push([0.0] * 8, [1.0] * 8), list)),
    ('quiet_gain_one', lambda: (_s().push([0.0] * 8, [1.0] * 8), abs(_s().gain() - 1.0) < 1e-9)[1]),
    ('below_knee_unity', lambda: (_s().push([0.1] * 8, [1.0] * 8), abs(_s().gain() - 1.0) < 1e-9)[1]),
    ('loud_ducks', lambda: (_s().push([5.0] * 8, [1.0] * 8), _s().gain() < 1.0)[1]),
    ('zone_len', lambda: len(_s().soft_zone()) == 2),
    ('zone_order', lambda: (_s().soft_zone(), _s().soft_zone()[0] < _s().soft_zone()[1])[1]),
    ('continuity', lambda: (lambda x: (x.push([0.49] * 8, [1.0] * 8), x.gain(), x.push([0.51] * 8, [1.0] * 8), abs(x.gain() - 1.0) < 0.2)[3])(sideknee.SideKnee(0.5, 4.0, 0.1, 0.2))),
    ('reduction_nonneg', lambda: (_s().push([5.0] * 8, [1.0] * 8), _s().reduction_db())[1] >= 0.0),
    ('env_float', lambda: (_s().push([1.0] * 8, [1.0] * 8), isinstance(_s().env(), float))[1]),
    ('len_mismatch', lambda: (_s().push([0.0] * 8, [1.0] * 8), _raises(lambda: _s().push([0.0] * 4, [1.0] * 8)))[1]),
    ('bad_threshold', lambda: (_s().gain(), _raises(lambda: sideknee.SideKnee(0.0, 4.0, 0.1, 0.2)))[1]),
    ('bad_ratio', lambda: (_s().gain(), _raises(lambda: sideknee.SideKnee(0.5, 0.5, 0.1, 0.2)))[1]),
    ('bad_knee', lambda: (_s().gain(), _raises(lambda: sideknee.SideKnee(0.5, 4.0, 0.1, 1.5)))[1]),
    ('bounded', lambda: all(abs(v) <= 1.0 + 1e-9 for v in _s().push([0.0] * 8, [1.0] * 8))),
    ('perf_1m', lambda: _under(lambda: _s().push([0.6] * 1000000, [0.5] * 1000000), 0.3)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
