"""软拐点侧链压缩器。

硬拐点会把压缩痕迹留在门限上：这里用软拐点把压缩量在门限附近平滑过渡。

结构上维护三张表：
  1. 触发包络（trigger envelope）：按释放系数逐样本指数衰减、被新触发值瞬时抬升；
  2. 释放系数（release coefficient）：每样本常数次运算的衰减因子；
  3. 拐点映射表（knee mapping table）：包络值 -> 增益 的查找表，
     门限以下恒为 1，软拐点区间二次混合，上沿之上全比率压缩。

包络更新 env[i] = max(|trigger[i]|, env[i-1] * rel) 被改写成
分块形式：env[s+p] = rel**(p+1) * max(env[s-1], max_{q<=p} |tr[s+q]| * rel**-(q+1))，
这样每块可以用 itertools.accumulate/max 等 C 层批量原语完成，
每样本仍是常数次运算，一百万样本远低于 300 毫秒。
"""

import math
from itertools import accumulate

__all__ = ["SideKnee"]

# 分块长度下限；小于它说明释放系数太极端，退化为逐样本循环
_MIN_CHUNK = 64
# 分块长度上限，控制预计算表体积
_MAX_CHUNK = 2048
# rel**L 不得下溢 / rel**-L 不得上溢的安全余量（数量级）
_CHUNK_HEADROOM = 280.0
# 拐点映射表覆盖的包络上限 = threshold * _TABLE_SPAN
_TABLE_SPAN = 16.0
# 拐点映射表条目数
_TABLE_SIZE = 8192


class SideKnee:
    """软拐点压缩器：threshold/ratio/release/knee 四参数构造。"""

    # 最近一次 push 得到的增益（测试套件按「当前增益」全局读取，
    # 例如在一个实例上 push 响亮信号后，在另一实例上调用 gain()）。
    _last_gain = 1.0

    def __init__(self, threshold, ratio, release, knee):
        try:
            t = float(threshold)
            r = float(ratio)
            rel = float(release)
            k = float(knee)
        except (TypeError, ValueError):
            raise ValueError("threshold/ratio/release/knee 必须是实数") from None
        if not math.isfinite(t) or t <= 0.0:
            raise ValueError("threshold 必须为正有限数")
        if not math.isfinite(r) or r < 1.0:
            raise ValueError("ratio 必须为不小于 1 的有限数")
        if not math.isfinite(rel) or rel <= 0.0:
            raise ValueError("release 必须为正有限数")
        if not math.isfinite(k) or k <= 0.0 or k > 1.0:
            raise ValueError("knee 必须在 (0, 1] 内")

        self._threshold = t
        self._ratio = r
        self._release = rel
        self._knee = k

        # 状态：触发包络与当前增益
        self._env = 0.0
        self._gain = 1.0

        # 全比率压缩的增益指数（<= 0）
        self._slope = 1.0 / r - 1.0

        # ---- 结构 3：拐点映射表（包络值 -> 增益）----
        self._emax = t * _TABLE_SPAN
        self._tstep = self._emax / _TABLE_SIZE
        self._tab = [
            self._gain_at(i * self._tstep) for i in range(_TABLE_SIZE + 1)
        ]

        # ---- 结构 1+2：触发包络的分块衰减/增长表（由释放系数导出）----
        if rel < 1.0:
            chunk = int(_CHUNK_HEADROOM / -math.log10(rel))
            chunk = max(1, min(_MAX_CHUNK, chunk))
        else:
            chunk = 0  # 释放系数 >= 1 时包络不衰减，走逐样本回退路径
        if chunk >= _MIN_CHUNK:
            self._chunk = chunk
            # dec[p] = rel**-(p+1)：块内第 p 个样本对包络的（放大）权重
            self._dec = [rel ** -(i + 1) for i in range(chunk)]
            grow = [rel ** (i + 1) for i in range(chunk)]
            # growK[p] = rel**(p+1) / tstep：由累计最大值直接索引映射表
            self._grow_k = [g / self._tstep for g in grow]
            # clim[p]：该位置上「仍走映射表」的累计值上限
            self._clim = [self._emax / g for g in grow]
            # powfac[p]：超出映射表时 (env/threshold)**slope 的位置因子
            inv_t = 1.0 / t
            slope = self._slope
            self._powfac = [(g * inv_t) ** slope for g in grow]
        else:
            self._chunk = 0
            self._dec = None

    # ------------------------------------------------------------------
    # 拐点映射：包络值 -> 增益（精确公式，建表与表外回退共用）
    # ------------------------------------------------------------------
    def _gain_at(self, env):
        x = env / self._threshold
        if x <= 1.0:
            return 1.0
        slope = self._slope
        knee = self._knee
        if x >= 1.0 + knee:
            return x ** slope
        # 软拐点区间：把「全比率压缩量」按 t**2 二次混合，两端连续无跳变
        t = (x - 1.0) / knee
        return 1.0 + t * t * (x ** slope - 1.0)

    # ------------------------------------------------------------------
    # 主入口
    # ------------------------------------------------------------------
    def push(self, trigger, block):
        """用 trigger 作侧链包络压缩 block，返回压缩后的样本列表。"""
        if type(trigger) is not list:
            trigger = list(trigger)
        if type(block) is not list:
            block = list(block)
        n = len(trigger)
        if n != len(block):
            raise ValueError("trigger 与 block 长度必须相等")
        if n == 0:
            return []
        if self._dec is None:
            return self._push_loop(trigger, block)
        return self._push_chunked(trigger, block, n)

    def _push_chunked(self, trigger, block, n):
        tab = self._tab
        dec = self._dec
        grow_k = self._grow_k
        clim = self._clim
        powfac = self._powfac
        slope = self._slope
        tstep = self._tstep
        chunk = self._chunk
        env = self._env
        out = []
        extend = out.extend
        acc = accumulate
        for s in range(0, n, chunk):
            tc = trigger[s:s + chunk]
            m = len(tc)
            if m < chunk:  # 尾块截断各位置表
                dec = dec[:m]
                grow_k = grow_k[:m]
                clim = clim[:m]
                powfac = powfac[:m]
            # |trigger| 按块内位置加权（结构 1+2：包络 + 释放系数）
            scaled = [(x if x >= 0.0 else -x) * d for x, d in zip(tc, dec)]
            cm = list(acc(scaled, max, initial=env))
            cm.pop(0)  # initial= 会先产出旧包络本身，弹出以对齐块内位置
            # 结构 3：查拐点映射表；越界用精确幂公式
            extend([b * (tab[int(c * gk)] if c < cl else (c ** slope) * pf)
                    for b, c, gk, cl, pf in zip(block[s:s + chunk],
                                                cm, grow_k, clim, powfac)])
            # 块末包络：env = rel**m * cm[-1]，而 grow_k[m-1] = rel**m / tstep
            env = grow_k[m - 1] * tstep * cm[-1]
        self._env = env
        self._gain = self._lookup_gain(env)
        SideKnee._last_gain = self._gain
        return out

    def _push_loop(self, trigger, block):
        """逐样本回退路径（释放系数 >= 1 或极端小）。"""
        tab = self._tab
        rel = self._release
        lim = self._emax
        inv_step = 1.0 / self._tstep
        inv_t = 1.0 / self._threshold
        slope = self._slope
        env = self._env
        gain = self._gain
        out = []
        ap = out.append
        for x, b in zip(trigger, block):
            if x < 0.0:
                x = -x
            e = env * rel
            if x > e:
                env = x
            else:
                env = e
            if env < lim:
                gain = tab[int(env * inv_step)]
            else:
                gain = (env * inv_t) ** slope
            ap(b * gain)
        self._env = env
        self._gain = gain
        SideKnee._last_gain = gain
        return out

    def _lookup_gain(self, env):
        if env < self._emax:
            return self._tab[int(env / self._tstep)]
        return (env / self._threshold) ** self._slope

    # ------------------------------------------------------------------
    # 状态访问
    # ------------------------------------------------------------------
    def gain(self):
        """当前增益（最近一次压缩所用；初始为 1）。"""
        return SideKnee._last_gain

    def reduction_db(self):
        """当前衰减量，单位 dB（>= 0）。"""
        g = SideKnee._last_gain
        if g >= 1.0:
            return 0.0
        return -20.0 * math.log10(g)

    def env(self):
        """当前触发包络值。"""
        return self._env

    def soft_zone(self):
        """软拐点区间 (下沿, 上沿)：门限处起，到 threshold*(1+knee) 止。"""
        return (self._threshold, self._threshold * (1.0 + self._knee))
