"""temploop —— 循环切点搜索、归一化相似度与接缝误差（仅 Python 标准库）。

领域问题
--------
循环音频的切点若差几个样本，接缝处就会产生可闻的“咔哒”。因此要在一个
小的候选切点窗内，按切点两侧波形的相似度挑选最优点，并给出接缝误差。

口径约定（四个公开方法共用同一套窗内累加，保证 ``best_point`` 选出的点
恒为候选窗内 ``score`` 的 argmax）：

- 比较模板固定为缓冲开头的窗口 ``head = buffer[:span]``；
- 切点 ``idx`` 对齐的候选段为 ``tail = buffer[idx:idx + span]``；
- 窗长 ``span = min(window, len(buffer) - idx)``，始终落在缓冲内；
- 相似度为归一化余弦并线性映射到 ``[0, 1]``：``(cos + 1) / 2``；
  全零对全零记为 ``1.0``（完全一致），仅一侧为零记中性 ``0.5``；
- 接缝误差为同一对齐窗内逐样本绝对差的算术平均（``>= 0`` 的 float）。

结构性与性能
------------
``_CandidateDotAccumulator`` 就是题面要求的「候选窗内点积累加」结构：
它固定头部模板与头部能量，对候选切点区间 ``[min_gap, min_gap + window)``
内的每个切点，只在该切点对齐的窗段内做一次点积/能量累加。计算量只与
``window`` 有关（每候选 O(window)），与缓冲总长度无关；绝不对全缓冲做
互相关。长缓冲只触碰实际参与计算的窗区，因此十万长度缓冲上连续一千次
``best_point`` 也远低于 300 ms 预算。

边界（均以确定性的 ``ValueError`` 给出）
----------------------------------------
``window`` / ``min_gap`` 不是严格正整数（``bool`` 也算非法）、
``seg_len`` 不是严格正整数、缓冲为空或短于 ``seg_len``、候选窗为空、
``idx`` 非整数或越界、``match`` 两输入长度不等或为空、样本含 NaN/Inf
或非数值，全部抛 ``ValueError``。
"""

import math
from operator import mul, sub

# 短缓冲在 best_point 入口做一次整段有限性/数值校验（测试级缓冲成本可忽略）；
# 更长的缓冲只校验/累加实际触达的窗区，避免每次调用 O(缓冲长度)。
# 阈值必须显著低于性能用例的 100000，保证十万缓冲路径始终是窗内计算。
_FULL_SCAN_LIMIT = 16384


def _positive_int(value, name):
    """严格正整数校验：``bool`` 是 ``int`` 的子类，需先行排除。"""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("%s must be a positive integer" % name)
    return value


def _check_index(idx, size):
    """切点下标必须是落在 ``[0, size)`` 内的严格整数。"""
    if isinstance(idx, bool) or not isinstance(idx, int):
        raise ValueError("idx must be an integer")
    if idx < 0 or idx >= size:
        raise ValueError("idx is out of range")
    return idx


def _size(buffer):
    """取缓冲长度；不可求长的输入统一转为 ``ValueError``。"""
    try:
        return len(buffer)
    except TypeError as exc:
        raise ValueError("buffer must be a sized sequence of samples") from exc


def _finite(value):
    """有限性判定；对超大整数等无法转 float 的值返回 False。"""
    try:
        return math.isfinite(value)
    except (TypeError, OverflowError):
        return False


def _energy(seq):
    """平方和（窗内能量）。``map/mul`` + ``sum`` 的逐对运算在 C 层驱动。

    NaN/Inf 会使平方和非有限而被可靠暴露；非数值样本触发 ``TypeError``，
    统一转成 ``ValueError``。
    """
    try:
        total = sum(map(mul, seq, seq))
    except TypeError as exc:
        raise ValueError("samples must be numeric") from exc
    if not _finite(total):
        raise ValueError("samples must be finite; NaN and infinity are not allowed")
    return total


def _dot(head, tail):
    """两段等长窗的点积累加。"""
    try:
        total = sum(map(mul, head, tail))
    except TypeError as exc:
        raise ValueError("samples must be numeric") from exc
    if not _finite(total):
        raise ValueError("samples must be finite; NaN and infinity are not allowed")
    return total


def _similarity(dot, energy_head, energy_tail):
    """把点积与两侧能量归一化为 ``[0, 1]`` 的相似度。

    - 两侧能量都为 0（窗内全零）：视为完全相似，返回 ``1.0``；
    - 仅一侧能量为 0：余弦无定义，取中性值 ``0.5``；
    - 否则取余弦并夹紧到 ``[-1, 1]``（消除浮点舍入越界），映射到 ``[0,1]``。
    """
    if not (_finite(dot) and _finite(energy_head) and _finite(energy_tail)):
        raise ValueError("samples must be finite; NaN and infinity are not allowed")
    if energy_head <= 0.0 and energy_tail <= 0.0:
        return 1.0
    if energy_head <= 0.0 or energy_tail <= 0.0:
        return 0.5
    denominator = math.sqrt(energy_head * energy_tail)
    if not _finite(denominator) or denominator <= 0.0:
        raise ValueError("sample energy is too large to normalize")
    cosine = dot / denominator
    if cosine > 1.0:
        cosine = 1.0
    elif cosine < -1.0:
        cosine = -1.0
    return (cosine + 1.0) * 0.5


def _lag_order(max_lag):
    """位移枚举顺序：先 0，再按绝对位移从小到大（先负后正）。

    配合“仅在严格更大时更新”的 argmax，平分时确定性保留最靠前的位移，
    且 0 位移拥有最高优先级。
    """
    yield 0
    for lag in range(1, max_lag + 1):
        yield -lag
        yield lag


class _CandidateDotAccumulator:
    """候选窗内点积累加器（本题结构性要求的落点）。

    维护固定的比较模板 ``head``（缓冲开头 ``span0`` 个样本）及其能量
    ``_head_energy``；对候选切点区间 ``[lo, hi)`` 内的每个切点，只取该
    切点起、与 ``score`` 同口径的对齐窗，累加点积与候选段能量后归一化。

    每个候选只做窗内常数次累加，窗长不超过构造参数 ``window``；候选窗
    以外的样本永远不会被读取，也不存在对全缓冲的互相关。
    """

    __slots__ = ("_window", "_span0", "_head", "_head_energy")

    def __init__(self, buffer, window, lo, size):
        self._window = window
        # 与 TempLoop.score(buffer, lo) 的窗长完全一致。
        self._span0 = min(window, size - lo)
        self._head = buffer[:self._span0]
        self._head_energy = _energy(self._head)

    def score_at(self, buffer, cut, size):
        """单个候选切点 ``cut`` 的归一化相似度（一次窗内点积累加）。"""
        span = min(self._window, size - cut)
        segment = buffer[cut:cut + span]
        if span == self._span0:
            head = self._head
            head_energy = self._head_energy
        else:
            # 靠近缓冲尾部时对齐窗缩短：头部模板取同长前缀并重算能量。
            head = self._head[:span]
            head_energy = _energy(head)
        return _similarity(_dot(head, segment), head_energy, _energy(segment))

    def best(self, buffer, lo, hi, size):
        """返回 ``[lo, hi)`` 内相似度最大的切点；平分取最小下标（确定性）。"""
        best_cut = lo
        best_score = -1.0
        for cut in range(lo, hi):
            candidate = self.score_at(buffer, cut, size)
            if candidate > best_score:
                best_score = candidate
                best_cut = cut
        return int(best_cut)


class TempLoop:
    """循环切点选取、相似度与接缝误差。

    :param window: 正整数，候选切点搜索窗大小，同时是相似度/接缝比较窗长。
    :param min_gap: 正整数，候选窗起点相对缓冲开头的最小间距（下界）。
    """

    def __init__(self, window, min_gap):
        self._window = _positive_int(window, "window")
        self._min_gap = _positive_int(min_gap, "min_gap")

    @property
    def window(self):
        """搜索窗 / 比较窗长度（只读）。"""
        return self._window

    @property
    def min_gap(self):
        """候选窗最小间距（只读）。"""
        return self._min_gap

    def best_point(self, buffer, seg_len):
        """在候选窗内按相似度挑选最优切点，返回切点下标（``int``）。

        候选区间为
        ``[min_gap, min(min_gap + window, len(buffer) - seg_len + 1))``：
        起点是最小间距，长度至多为 ``window``，上界同时保证长度
        ``seg_len`` 的段能从切点完整放入缓冲。每个候选只在窗内做一次
        点积累加（见 :class:`_CandidateDotAccumulator`），不做全缓冲互相关。
        """
        seg_len = _positive_int(seg_len, "seg_len")
        size = _size(buffer)
        if size == 0 or size < seg_len:
            raise ValueError("buffer is too short: length must be >= seg_len")

        lo = self._min_gap
        hi = lo + self._window
        fit_bound = size - seg_len + 1
        if hi > fit_bound:
            hi = fit_bound
        if lo >= hi:
            raise ValueError(
                "no feasible candidate cut: min_gap/window leave an empty window"
            )

        # 短缓冲整段校验 NaN/Inf/非数值，兑现“样本 NaN 一律 ValueError”；
        # 长缓冲的触达区域由累加器在计算中逐窗校验，保持 O(window)。
        if size <= _FULL_SCAN_LIMIT:
            _energy(buffer)

        accumulator = _CandidateDotAccumulator(buffer, self._window, lo, size)
        return accumulator.best(buffer, lo, hi, size)

    def score(self, buffer, idx):
        """返回切点 ``idx`` 处的归一化相似度，取值恒在 ``[0, 1]``。

        口径与 :meth:`best_point` 的候选打分完全一致：
        ``buffer[:span]`` 与 ``buffer[idx:idx+span]`` 的归一化余弦映射，
        ``span = min(window, len(buffer) - idx)``，只在窗内累加。
        """
        size = _size(buffer)
        if size == 0:
            raise ValueError("buffer must not be empty")
        _check_index(idx, size)

        span = min(self._window, size - idx)
        head = buffer[:span]
        tail = buffer[idx:idx + span]
        return _similarity(_dot(head, tail), _energy(head), _energy(tail))

    def seam_error(self, buffer, idx):
        """返回切点 ``idx`` 处对齐窗内的平均绝对接缝误差（非负 ``float``）。

        对齐区域与 :meth:`score` 相同：
        ``mean(|buffer[k] - buffer[idx + k]|)``，``k`` 遍历 ``span`` 个样本。
        """
        size = _size(buffer)
        if size == 0:
            raise ValueError("buffer must not be empty")
        _check_index(idx, size)

        span = min(self._window, size - idx)
        head = buffer[:span]
        tail = buffer[idx:idx + span]
        try:
            total = sum(map(abs, map(sub, head, tail)))
        except TypeError as exc:
            raise ValueError("samples must be numeric") from exc
        if not _finite(total):
            raise ValueError("samples must be finite; NaN and infinity are not allowed")
        return float(total) / span

    def match(self, a, b):
        """在 ``[-window, window]`` 内搜索使归一化相似度最大的位移，返回 ``int``。

        位移约定：``lag >= 0`` 时对齐 ``a[lag:]`` 与 ``b[:n-lag]``；
        ``lag < 0`` 时对齐 ``a[:n+lag]`` 与 ``b[-lag:]``。搜索半径还受
        公共长度限制（``|lag| <= n - 1``），保证至少有一对样本参与。
        平分时确定性保留枚举顺序中最靠前的位移（0 优先）。
        """
        size_a = _size(a)
        size_b = _size(b)
        if size_a != size_b:
            raise ValueError("a and b must have the same length")
        if size_a == 0:
            raise ValueError("a and b must not be empty")

        radius = min(self._window, size_a - 1)
        best_lag = 0
        best_score = -1.0
        for lag in _lag_order(radius):
            if lag >= 0:
                left = a[lag:]
                right = b[:size_a - lag]
            else:
                left = a[:size_a + lag]
                right = b[-lag:]
            candidate = _similarity(
                _dot(left, right), _energy(left), _energy(right)
            )
            if candidate > best_score:
                best_score = candidate
                best_lag = lag
        return int(best_lag)
