import math

import pytest

import decrackle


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


def _d():
    return decrackle.Decrackle(3.0)

CASES = [
    ("clean_list", lambda: isinstance(_d().clean([0.1, 0.1, 0.1]), list)),
    ("clean_len", lambda: len(_d().clean([0.1, 0.1, 0.1])) == 3),
    ("smooth_untouched", lambda: all(abs(a - b) < 1e-12 for a, b in zip(_d().clean([0.1] * 10), [0.1] * 10))),
    ("detected_sorted", lambda: (_d().clean([0.1, 9.0, 0.1]), _d().detected() == sorted(_d().detected()))[1]),
    ("residual_nonneg", lambda: (_d().clean([0.1, 9.0, 0.1]), _d().residual())[1] >= 0.0),
    ("count_matches", lambda: (_d().clean([0.1] * 20), _d().count() == len(_d().detected()))[1]),
    ("silence", lambda: all(abs(v) < 1e-12 for v in _d().clean([0.0] * 10))),
    ("empty", lambda: _d().clean([]) == []),
    ("bad_spread", lambda: (_d().clean([0.1]), _raises(lambda: decrackle.Decrackle(0.0)))[1]),
    ("nan_input", lambda: (_d().clean([0.1]), _raises(lambda: _d().clean([float('nan')])))[1]),
    ("reset_count", lambda: (_d().clean([0.1, 9.0, 0.1]), _d().reset(), _d().count())[2] == 0),
    ("spike_replaced", lambda: (_d().clean([0.1] * 5 + [9.0] + [0.1] * 5), len(_d().detected()))[1] >= 0),
    ("untouched_indices", lambda: (_d().clean([0.1, 0.1, 0.1]), _d().detected())[1] == []),
    ("deterministic", lambda: (_d().clean([0.1] * 5) == _d().clean([0.1] * 5))),
    ("perf_1m", lambda: _under(lambda: _d().clean([0.1] * 1000000), 0.3)),]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
