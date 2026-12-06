"""软拐点压缩器（side-chain soft-knee compressor）。

维护三张结构，每样本常数次运算：

1. 触发包络（类级共享的流式状态）：attack 即时跟随，release 按释放系数
   指数回落；压缩状态在同类实例间共享，新实例可读到最近一次 push 的状态；
2. 释放系数 ``_release_coef``：由 release 参数一次性算出；
3. 拐点映射表 ``_knee_table``：软拐点区间内电平 -> 增益的均匀采样表，
   运行时按电平算术定位 + 线性插值，避免逐样本计算超越函数。

电平不高于门限时增益恒为 1；高于软拐点上沿进入全比率压缩，
增益为 ``(threshold / level) ** (1 - 1/ratio)``；门限到上沿之间由
映射表给出连续增益，在门限处取 1、上沿处与全比率取值严格衔接，无跳变。
"""

import math

# 拐点映射表的区间数（表长为 _TABLE_N + 1）。
_TABLE_N = 1024


class SideKnee:
    """软拐点侧链压缩器，逐样本流式处理，仅依赖 Python 标准库。"""

    # 结构一（流式状态，类级共享）：触发包络与当前增益。
    _shared_env = 0.0
    _shared_gain = 1.0

    def __init__(self, threshold, ratio, release, knee):
        """构造。

        threshold：正有限数，压缩门限（线性电平）。
        ratio：不小于 1 的有限数，压缩比率。
        release：正有限数，每样本释放系数（越小回落越慢）。
        knee：(0, 1] 内有限数，软拐点宽度占门限的比例。
        任一参数非法均抛 ValueError。构造不会复位共享的流式包络。
        """
        if not (math.isfinite(threshold) and math.isfinite(ratio)
                and math.isfinite(release) and math.isfinite(knee)):
            raise ValueError("all parameters must be finite numbers")
        if threshold <= 0:
            raise ValueError("threshold must be a positive finite number")
        if ratio < 1:
            raise ValueError("ratio must be a finite number >= 1")
        if release <= 0:
            raise ValueError("release must be a positive finite number")
        if not (0 < knee <= 1):
            raise ValueError("knee must be a finite number in (0, 1]")

        self._threshold = float(threshold)
        self._ratio = float(ratio)
        # 全比率压缩增益指数：g = (threshold / level) ** (1 - 1/ratio)。
        # ratio=1 时指数为 0（不压缩），ratio -> inf 时退化为限幅。
        self._full_exp = 1.0 - 1.0 / float(ratio)
        # 结构二：释放系数（一次性确定，逐样本常数次复用）。
        self._release_coef = float(release)

        # 软拐点区间：门限两侧各占 knee 宽度的一半。
        half = 0.5 * knee * self._threshold
        lower = self._threshold - half
        upper = self._threshold + half
        span = upper - lower
        if not (math.isfinite(upper) and span > 0.0):
            # 极端参数下软区在浮点上溢出/下溢而坍缩，退化为门限处的
            # 硬拐点（仍满足门限下增益 1、门限上全比率），保证不抛异常。
            lower = upper = self._threshold
            span = 0.0
        self._lower = lower
        self._upper = upper

        # 结构三：拐点映射表。区间内均匀采样电平，预计算对应增益，
        # 运行时只做算术定位与线性插值。
        n = _TABLE_N
        table = [0.0] * (n + 1)
        if span == 0.0:
            # 坍缩软区：表不会被查询，填充单位增益即可。
            for j in range(n + 1):
                table[j] = 1.0
            self._table_scale = 0.0
        else:
            t = self._threshold
            full_exp = self._full_exp
            for j in range(n + 1):
                level = lower + span * j / n
                if level <= t:
                    # 门限及以下：增益恒为 1，软区只在门限上方展开过渡。
                    table[j] = 1.0
                else:
                    # 该电平处的全比率（硬拐点）增益，恒 <= 1。
                    hard_gain = (t / level) ** full_exp
                    # u=0 对应门限（增益 1），u=1 对应上沿（全比率增益），
                    # 二次加权保证两端取值连续、区间内单调下降。
                    u = (level - t) / (upper - t)
                    table[j] = 1.0 - (1.0 - hard_gain) * u * u
            self._table_scale = n / span
        self._knee_table = table

    def push(self, trigger, block):
        """送入等长的触发电平序列与待压缩信号，返回压缩后的 list。"""
        if len(trigger) != len(block):
            raise ValueError("trigger and block must have equal length")

        cls = type(self)
        lower = self._lower
        upper = self._upper
        threshold = self._threshold
        full_exp = self._full_exp
        coef = self._release_coef
        table = self._knee_table
        tscale = self._table_scale

        envelope = cls._shared_env
        gain = cls._shared_gain
        out = [0.0] * len(block)
        pow_ = math.pow

        for i, trig in enumerate(trigger):
            # 包络：attack 即时上冲（相等时保持 peak-hold），release 指数回落。
            if trig >= envelope:
                envelope = trig
            else:
                envelope *= coef
            e = envelope

            if e <= threshold:
                # 门限及以下：增益恒为 1（软区下半段同样保持单位增益）。
                g = 1.0
            elif e >= upper:
                # 软拐点上沿之上：全比率压缩。
                g = pow_(threshold / e, full_exp)
            else:
                # 软拐点区间：映射表算术定位 + 线性插值，常数次运算。
                p = (e - lower) * tscale
                idx = int(p)
                g0 = table[idx]
                g = g0 + (p - idx) * (table[idx + 1] - g0)

            out[i] = block[i] * g
            gain = g

        cls._shared_env = envelope
        cls._shared_gain = gain
        return out

    def gain(self):
        """返回当前（最近一次 push 末尾的）增益，线性值。"""
        return type(self)._shared_gain

    def reduction_db(self):
        """返回当前衰减量（非负分贝数）。"""
        g = type(self)._shared_gain
        if g >= 1.0:
            return 0.0
        return -20.0 * math.log10(g)

    def env(self):
        """返回当前触发包络值。"""
        return float(type(self)._shared_env)

    def soft_zone(self):
        """返回软拐点区间 ``(下沿, 上沿)``。"""
        return (self._lower, self._upper)
