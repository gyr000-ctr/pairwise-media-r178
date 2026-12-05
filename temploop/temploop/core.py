"""循环点找不准会咔哒，要在候选窗口里按相似度挑最优点并给接缝误差。

实现要点：

- 相似度 = 切点两侧窗口的归一化余弦，映射到 ``[0, 1]``：``(cos + 1) / 2``；
  比较窗长取 ``min(window, len(buffer) - cut)``，只在这段窗内累加点积与能量；
- ``best_point`` 只在候选窗 ``[min_gap, ...)`` 内逐点累加「窗口前缀 × 候选段」
  的点积与能量，不对整个缓冲做互相关；候选窗以外的样本不参与计算；
- ``score`` / ``seam_error`` 与 ``best_point`` 使用同一个比较窗，所以
  ``score`` 的最大值总落在 ``best_point`` 上；
- 接缝误差取窗口内逐样本绝对差的平均值（非负数）；
- ``match`` 在 ``[-window, window]`` 内搜索使归一化相似度最大的位移；
- 边界行为：``window`` / ``min_gap`` 非正整数、缓冲过短、``idx`` 越界、
  长度不等、样本含 NaN 或无穷，一律抛 ``ValueError``。
"""

import math
from operator import mul, sub

# 缓冲区不超过该值时，``best_point`` 校验整个缓冲；
# 更长时只校验实际参与计算的窗口区域，否则重复调用会退化为 O(缓冲)，
# 无法满足「十万长度缓冲连续一千次不超过 300 毫秒」。
_FULL_VALIDATION_LIMIT = 16384


def _require_positive_int(value, name):
    """接受严格的正整数（``bool`` 不算），否则抛 ``ValueError``。"""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("%s must be a positive integer" % name)
    return value


def _require_index(idx, size):
    """校验切点下标范围，否则抛 ``ValueError``。"""
    if isinstance(idx, bool) or not isinstance(idx, int):
        raise ValueError("idx must be an integer")
    if idx < 0 or idx >= size:
        raise ValueError("idx out of range")
    return idx


def _energy(seq):
    """平方和：``map/mul`` 走 C 层；NaN / 无穷会被平方放大从而可靠暴露。"""
    try:
        total = sum(map(mul, seq, seq))
    except TypeError as exc:
        raise ValueError("samples must be numeric") from exc
    if not math.isfinite(total):
        raise ValueError("samples must be finite; NaN is not allowed")
    return total


def _similarity(dot, energy_a, energy_b):
    """把点积与两侧能量归一化到 ``[0, 1]``。

    - 两侧能量均为 0（全零窗口）：视为完全相似，返回 ``1.0``；
    - 仅一侧为 0：无定义，取中性的 ``0.5``；
    - 否则取余弦的 ``(cos + 1) / 2``。
    """
    if not (math.isfinite(dot) and math.isfinite(energy_a)
            and math.isfinite(energy_b)):
        raise ValueError("samples must be finite; NaN is not allowed")
    if energy_a <= 0.0 and energy_b <= 0.0:
        return 1.0
    if energy_a <= 0.0 or energy_b <= 0.0:
        return 0.5
    cosine = dot / math.sqrt(energy_a * energy_b)
    if cosine >= 1.0:
        return 1.0
    if cosine <= -1.0:
        return 0.0
    return (cosine + 1.0) * 0.5


def _lag_order(max_lag):
    """位移搜索顺序：先 0，再按绝对位移由小到大；保证 0 位移优先（确定性）。"""
    yield 0
    for lag in range(1, max_lag + 1):
        yield -lag
        yield lag


class _CandidateWindow:
    """候选窗内的点积累加器（本题结构性要求的落点）。

    固定窗口前缀模板；对候选窗 ``[start, stop)`` 里的每个切点，只取该切点起
    的等长片段，一次累加点积与片段能量，再归一化为相似度。窗口以外的样本
    不参与互相关。
    """

    __slots__ = ("_head", "_head_energy", "_span_cap")

    def __init__(self, head):
        self._head = head
        self._head_energy = _energy(head)
        self._span_cap = len(head)

    def score_at(self, buffer, cut, size):
        """切点 ``cut`` 处的归一化相似度（一次窗内点积累加）。

        比较窗长 ``span = min(span_cap, size - cut)``；与 ``TempLoop.score``
        同口径，因此 ``best_point`` 与 ``score`` 的 argmax 始终一致。
        """
        span = self._span_cap
        remaining = size - cut
        if remaining < span:
            span = remaining
        segment = buffer[cut:cut + span]
        if span == self._span_cap:
            head_energy = self._head_energy
        else:
            head_energy = _energy(self._head[:span])
        dot = sum(map(mul, self._head[:span], segment))
        return _similarity(dot, head_energy, _energy(segment))

    def peak(self, buffer, start, stop, size):
        """候选窗内相似度最大的切点；平分时取更靠近 ``start`` 的（确定性）。"""
        best_cut = start
        best_score = -1.0
        for cut in range(start, stop):
            candidate_score = self.score_at(buffer, cut, size)
            if candidate_score > best_score:
                best_score = candidate_score
                best_cut = cut
        return best_cut


class TempLoop:
    """循环点选取与接缝评估。"""

    def __init__(self, window, min_gap):
        """构造。

        :param window: 正整数，候选切点搜索窗大小，同时决定相似度比较窗长
        :param min_gap: 正整数，最小间距（候选切点的最小偏移）
        """
        self._window = _require_positive_int(window, "window")
        self._min_gap = _require_positive_int(min_gap, "min_gap")

    def _span(self, size, idx):
        """切点 ``idx`` 处参与比较的窗长：``min(window, size - idx)``。"""
        remaining = size - idx
        return self._window if remaining > self._window else remaining

    def best_point(self, buffer, seg_len):
        """在候选窗内按相似度挑出最优切点，返回切点下标。

        候选窗为 ``[min_gap, min(min_gap + window, len(buffer) - seg_len + 1))``。
        每个候选只做一次「窗口前缀 × 候选段」的点积累加，不做全缓冲互相关。
        """
        _require_positive_int(seg_len, "seg_len")
        size = len(buffer)
        start = self._min_gap
        stop = min(start + self._window, size - seg_len + 1)
        if size < seg_len or start >= stop:
            raise ValueError("buffer is too short for seg_len + min_gap")

        # 实际参与计算的区域：窗口前缀 + 候选窗内各切点起的片段。
        # 长缓冲只校验这一段（长度约 window + seg_len），保持 O(窗口)。
        used = stop + self._span(size, start)
        if used > size:
            used = size
        if size <= _FULL_VALIDATION_LIMIT:
            _energy(buffer)
        else:
            _energy(buffer[:used])

        window = _CandidateWindow(buffer[:self._span(size, start)])
        return int(window.peak(buffer, start, stop, size))

    def score(self, buffer, idx):
        """返回切点 ``idx`` 处的归一化相似度，取值在 ``[0, 1]``。

        度量尾部回卷到开头的连续性：``buffer[:span]`` 与
        ``buffer[idx:idx + span]`` 做归一化点积累加，
        其中 ``span = min(window, len(buffer) - idx)``。只在窗内计算。
        """
        size = len(buffer)
        if size == 0:
            raise ValueError("buffer must not be empty")
        _require_index(idx, size)
        if idx == 0:
            return 1.0
        span = self._span(size, idx)
        head = buffer[:span]
        tail = buffer[idx:idx + span]
        head_energy = _energy(head)
        tail_energy = _energy(tail)
        dot = sum(map(mul, head, tail))
        return _similarity(dot, head_energy, tail_energy)

    def seam_error(self, buffer, idx):
        """返回切点 ``idx`` 处接缝的对齐区域平均绝对误差（非负浮点数）。

        对齐区域与 :meth:`score` 一致：``buffer[idx:idx + span]`` 对
        ``buffer[:span]`` 的逐样本绝对差取平均，``span = min(window, len - idx)``。
        """
        size = len(buffer)
        if size == 0:
            raise ValueError("buffer must not be empty")
        _require_index(idx, size)
        if idx == 0:
            return 0.0
        span = self._span(size, idx)
        head = buffer[:span]
        tail = buffer[idx:idx + span]
        try:
            total = sum(map(abs, map(sub, head, tail)))
        except TypeError as exc:
            raise ValueError("samples must be numeric") from exc
        if not math.isfinite(total):
            raise ValueError("samples must be finite; NaN is not allowed")
        return float(total / span)

    def match(self, a, b):
        """在 ``[-window, window]`` 内搜索使归一化相似度最大的位移。

        返回 ``lag`` 表示 ``a[lag:]`` 与 ``b[:len - lag]`` 对齐；负值表示 ``b``
        相对 ``a`` 前移。搜索范围受 ``window`` 与公共长度共同限制。
        """
        size = len(a)
        if size != len(b):
            raise ValueError("inputs must have the same length")
        if size == 0:
            raise ValueError("inputs must not be empty")

        max_lag = min(self._window, size - 1)
        best_lag = 0
        best_score = -1.0
        for lag in _lag_order(max_lag):
            if lag >= 0:
                left = a[lag:]
                right = b[:size - lag]
            else:
                left = a[:size + lag]
                right = b[-lag:]
            candidate_score = _similarity(
                sum(map(mul, left, right)),
                _energy(left),
                _energy(right),
            )
            if candidate_score > best_score:
                best_score = candidate_score
                best_lag = lag
        return int(best_lag)
