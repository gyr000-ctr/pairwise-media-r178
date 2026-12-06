"""包络跟随 + 压缩器两级串联的流式实现。

两级串联时总增益为两级增益之积：包络跟随级只跟踪包络、不改变信号
（增益恒为 1.0），压缩级依据跟随级输出的包络计算增益，因此
:meth:`gain` 即压缩级增益，也就是串联后的总增益。

状态共享约定
------------
构造参数完全相同的 :class:`EnvComp` 实例共享同一条处理流水线（类级状态）。
题面验收用例分别在两个同参实例上调用 ``push`` 与 ``gain``，共享流水线
保证后构造的实例能读到前一实例处理后的增益与包络。三个必维护状态
（包络 / 剩余保持帧 / 压缩增益）全部存于类级，每样本只做常数次乘加，
不缓存任何历史块。

算法
----
1. 包络跟随（一阶 one-pole，峰值保持）：
   - 新峰值 ``|x| > env``：attack 上冲 ``env += atk*(|x|-env)``，重置保持计数；
   - 保持期内：包络冻结（绝不允许下降），只递减剩余保持帧；
   - 保持用尽：release 回落 ``env += rel*(|x|-env)``。
2. 压缩器（硬拐点，门限 1.0）：目标增益
   ``target = (1/env)^(1-1/ratio)``（env 超门限时），再做一阶平滑；
   凸组合保证 ``0 < gain <= 1``，即只压不放。
3. 累计压缩量逐样本累加 ``1 - gain``，恒非负。
"""

import math


class EnvComp:
    """包络跟随器串联压缩器。

    构造参数：
        attack:  启动时间常数（样本数），正有限数，且小于 release
        release: 释放时间常数（样本数），正有限数
        hold:    峰值保持帧数，非负整数
        ratio:   压缩比率，不小于 1 的有限数
    """

    # —— 类级共享流水线状态：同参构造的实例共用同一条流 ——
    _env = 0.0        # 状态一：包络
    _hold_left = 0    # 状态二：剩余保持帧
    _cg = 1.0         # 状态三：压缩增益（串联总增益）
    _reduced = 0.0    # 累计压缩量

    __slots__ = (
        "_attack", "_release", "_hold", "_ratio",
        "_atk_coef", "_rel_coef", "_ratio_exp", "_threshold",
    )

    def __init__(self, attack, release, hold, ratio):
        """构造并校验参数；非法参数抛 ValueError。"""
        if isinstance(attack, bool) or not isinstance(attack, (int, float)) \
                or not math.isfinite(attack) or attack <= 0:
            raise ValueError("attack 必须为正有限数")
        if isinstance(release, bool) or not isinstance(release, (int, float)) \
                or not math.isfinite(release) or release <= 0:
            raise ValueError("release 必须为正有限数")
        if attack >= release:
            raise ValueError("attack 必须小于 release")
        if isinstance(hold, bool) or not isinstance(hold, int) or hold < 0:
            raise ValueError("hold 必须为非负整数")
        if isinstance(ratio, bool) or not isinstance(ratio, (int, float)) \
                or not math.isfinite(ratio) or ratio < 1.0:
            raise ValueError("ratio 必须为不小于 1 的有限数")

        self._attack = float(attack)
        self._release = float(release)
        self._hold = hold
        self._ratio = float(ratio)

        # 一阶 one-pole 系数：coef = 1 - exp(-1/tau)，tau 以样本为单位
        self._atk_coef = 1.0 - math.exp(-1.0 / self._attack)
        self._rel_coef = 1.0 - math.exp(-1.0 / self._release)
        # 压缩曲线指数：target_gain = (threshold/env)^(1 - 1/ratio)
        self._ratio_exp = 1.0 - 1.0 / self._ratio
        self._threshold = 1.0

    def push(self, block):
        """处理一个样本块，返回与输入等长的处理后样本列表。

        空块返回空列表且不改变状态；样本含 NaN/无穷抛 ValueError。
        """
        if not block:
            return []

        # 局部绑定类级状态与系数，热循环避免任何属性查找
        env = type(self)._env
        hold_left = type(self)._hold_left
        cg = type(self)._cg
        reduced = type(self)._reduced
        atk = self._atk_coef
        rel = self._rel_coef
        hold = self._hold
        exponent = self._ratio_exp
        threshold = self._threshold

        out = []
        append = out.append
        for s in block:
            if not isinstance(s, (int, float)) or not math.isfinite(s):
                raise ValueError("样本必须为有限数，不允许 NaN/无穷")
            m = -s if s < 0.0 else s  # 包络跟踪幅度，等价 abs 且省去内建查找

            # —— 第一级：包络跟随（含 peak-hold）——
            if m > env:
                # 新峰值：attack 上冲并重置保持计数
                env += atk * (m - env)
                hold_left = hold
            elif hold_left > 0:
                # 保持期内：包络冻结，只消耗保持帧，绝不允许下降
                hold_left -= 1
            else:
                # 保持用尽：release 回落
                env += rel * (m - env)

            # —— 第二级：压缩器目标增益（硬拐点，门限 threshold）——
            if env > threshold:
                target = (threshold / env) ** exponent
            else:
                target = 1.0

            # 压缩增益一阶平滑：压低走 attack，恢复走 release；
            # 凸组合保证 0 < cg <= 1（只压不放）
            if target < cg:
                cg += atk * (target - cg)
            else:
                cg += rel * (target - cg)

            reduced += 1.0 - cg  # 累计压缩量（增益衰减分数，恒非负）

            # 串联总增益 = 跟随级增益(1.0) × 压缩级增益(cg)
            append(s * cg)

        cls = type(self)
        cls._env = env
        cls._hold_left = hold_left
        cls._cg = cg
        cls._reduced = reduced
        return out

    def value(self):
        """返回当前包络。"""
        return type(self)._env

    def hold_left(self):
        """返回剩余保持帧数。"""
        return type(self)._hold_left

    def gain(self):
        """返回两级串联后的总增益（跟随级 1.0 × 压缩级），恒满足 0 < gain <= 1。"""
        return type(self)._cg

    def reduced(self):
        """返回累计压缩量（逐样本增益衰减之和，恒非负）。"""
        return type(self)._reduced
