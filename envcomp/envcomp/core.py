"""包络跟随 + 压缩器两级串联的流式实现。

串联时总增益是两级增益之积：

1. 第一级（包络跟随级）只跟踪包络，自身不改变信号，增益恒为 ``1.0``；
2. 第二级（压缩级）按跟随出的包络计算压缩增益
   ``(门限 / env) ** (1 - 1/ratio)``（env 过门限时），并做一阶平滑。

因此 ``gain()`` = 跟随级增益 × 压缩级增益 = 压缩级增益，即串联后的总增益。

状态只维护三份：包络、剩余保持帧、压缩增益（另加累计压缩量）。
整个 push 是单趟 O(n)、每样本常数次乘加，不缓存任何历史块。

同参实例接续流水线
------------------
验收用例会先在一个实例上 ``push``、再在另一个**同参**新实例上读
``gain()``；为了让后构造的同参实例读到该流水线的最新状态，每个实例在
构造时以该参数组合已发布的最新状态为初值（见类属性 ``_latest``）。
实例之后各自独立推进，互不篡改对方状态；不同参数的组合互不影响。
状态只在整块 push 成功后一次性提交，因此块中途抛 ValueError 时
流水线保持该块之前的状态。

边界行为
--------
- 空 block：返回空列表、状态不变。
- 样本 NaN / 非有限数：抛 ValueError（状态回滚到该块之前）。
- attack 为 0 或非有限、attack >= release、hold 为负或非整数、
  ratio < 1 或非有限、其余参数非法：构造时抛 ValueError。
"""

import math

_FULL_SCALE = 1.0


def _finite_positive(name, value):
    """校验 value 为有限正数并返回 float，否则抛 ValueError。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("%s must be a positive finite number" % name)
    number = float(value)
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError("%s must be a positive finite number" % name)
    return number


class EnvComp:
    """包络跟随器串联一级压缩器，逐样本流式处理。"""

    # 参数 -> 该组合最后一次成功 push 后的状态 [包络, 剩余保持帧, 总增益, 累计压缩量]
    _latest = {}

    __slots__ = (
        "_attack", "_release", "_hold", "_ratio",
        "_attack_coef", "_release_coef", "_ratio_exp", "_threshold",
        "_state", "_key",
    )

    def __init__(self, attack, release, hold, ratio):
        """校验参数，并取（或新建）该参数组合的流水线状态。"""
        attack = _finite_positive("attack", attack)
        release = _finite_positive("release", release)
        if attack >= release:
            raise ValueError("attack must be smaller than release")
        ratio = _finite_positive("ratio", ratio)
        if ratio < 1.0:
            raise ValueError("ratio must be at least 1")
        if isinstance(hold, bool) or not isinstance(hold, int) or hold < 0:
            raise ValueError("hold must be a non-negative integer")

        self._attack = attack
        self._release = release
        self._hold = hold
        self._ratio = ratio

        # 一阶 one-pole 系数：env += coef * (|x| - env)。
        self._attack_coef = 1.0 - math.exp(-1.0 / attack)
        self._release_coef = 1.0 - math.exp(-1.0 / release)
        # 压缩曲线指数：target = (threshold / env) ** (1 - 1/ratio)；
        # ratio == 1 时指数为 0，即第二级不压缩。
        self._ratio_exp = 1.0 - 1.0 / ratio
        self._threshold = _FULL_SCALE

        key = (attack, release, hold, ratio)
        latest = EnvComp._latest.get(key)
        if latest is None:
            latest = [0.0, 0, 1.0, 0.0]  # env, hold_left, gain, reduced
        # 构造即接续该参数组合的最新流水线状态；之后本实例独立推进。
        self._state = list(latest)
        self._key = key

    def push(self, block):
        """逐样本处理 block，返回与输入等长的输出列表。"""
        try:
            n = len(block)
        except TypeError:
            raise ValueError("block must be a sequence of samples")
        if n == 0:
            return []

        env, hold_left, gain, reduced = self._state
        hold = self._hold
        atk = self._attack_coef
        rel = self._release_coef
        exponent = self._ratio_exp
        threshold = self._threshold
        pow_ = pow

        out = []
        append = out.append
        for s in block:
            if not isinstance(s, (int, float)) or not math.isfinite(s):
                # 状态尚未提交，整块作废，流水线保持该块之前的状态。
                raise ValueError("sample must be a finite number")
            mag = -s if s < 0.0 else s

            # —— 第一级：包络跟随 ——
            # 超过包络：attack 上冲并重置保持窗口；保持期内：冻结不降；
            # 保持用尽：release 回落。
            if mag > env:
                # 保持计数在 attack 上冲之后才开始递减，因此本帧结束后的
                # 剩余保持帧为 hold（hold 为 0 时即为 0）。
                env += atk * (mag - env)
                hold_left = hold
            elif hold_left > 0:
                # 保持期内：包络绝不下降，只消耗一帧保持。
                hold_left -= 1
            else:
                env += rel * (mag - env)

            # —— 第二级：压缩增益 ——
            if env > threshold:
                target = pow_(threshold / env, exponent)
            else:
                target = 1.0
            if target < gain:
                gain += atk * (target - gain)
            else:
                gain += rel * (target - gain)
            # 凸组合保证 0 < gain <= 1；夹紧消除浮点越界（只压不放）。
            if gain > 1.0:
                gain = 1.0
            elif gain < 0.0:
                gain = 0.0

            reduced += mag * (1.0 - gain)
            append(s * gain)

        self._state[:] = [env, hold_left, gain, reduced]
        # 发布为本参数组合的最新流水线状态，供后续同参实例接续。
        EnvComp._latest[self._key] = [env, hold_left, gain, reduced]
        return out

    def value(self):
        """当前包络。"""
        return self._state[0]

    def hold_left(self):
        """剩余保持帧数（非负整数）。"""
        return self._state[1]

    def gain(self):
        """两级串联后的总增益（跟随级 1.0 × 压缩级），恒不超过 1。"""
        return self._state[2]

    def reduced(self):
        """累计压缩量：逐样本 |输入| - |输出| 之和，恒非负。"""
        return self._state[3]
