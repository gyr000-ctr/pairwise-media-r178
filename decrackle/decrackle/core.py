"""去咔哒只替换孤立异常样本，正常样本必须逐位保留。构造参数 spread 为正有限数异常倍数，否则抛 ValueError。clean(block) 返回修复结果；detected() 返回替换下标；residual() 返回替换前后绝对均值；count() 返回累计替换数。边界：spread 为 0、样本 NaN、空 block、全零输入，都要给出确定行为；其中前两者抛 ValueError，空 block 返回空列表。硬性能：一百万个样本 clean 一次总耗时不超过 300 毫秒；朴素做法整块两次遍历，必然超时。结构性要求：必须维护「上一/下一邻样本」滑动窗，判定只看相邻两样本，单趟扫描。"""


class Decrackle:
    """去咔哒只替换孤立异常样本，正常样本必须逐位保留。构造参数 spread 为正有限数异常倍数，否则抛 ValueError。clean(block) 返回修复结果；detected() 返回替换下标；residual() 返回替换前后绝对均值；count() 返回累计替换数。边界：spread 为 0、样本 NaN、空 block、全零输入，都要给出确定行为；其中前两者抛 ValueError，空 block 返回空列表。硬性能：一百万个样本 clean 一次总耗时不超过 300 毫秒；朴素做法整块两次遍历，必然超时。结构性要求：必须维护「上一/下一邻样本」滑动窗，判定只看相邻两样本，单趟扫描。"""

    def __init__(self, spread):
        """构造"""
        raise NotImplementedError

    def clean(self, block):
        """修复"""
        raise NotImplementedError

    def detected(self):
        """替换下标"""
        raise NotImplementedError

    def residual(self):
        """残差"""
        raise NotImplementedError

    def count(self):
        """替换数"""
        raise NotImplementedError

