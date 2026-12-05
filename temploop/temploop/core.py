"""循环点找不准会咔哒，要在候选窗口里按相似度挑最优点并给接缝误差。构造参数 window 为正整数搜索窗，min_gap 为正整数最小间距，否则抛 ValueError。best_point(buffer, seg_len) 返回最优切点；score(buffer, idx) 返回归一化相似度；seam_error(buffer, idx) 返回接缝误差；match(a, b) 返回最佳位移。边界：window 为 0、min_gap 为 0、buffer 过短、样本 NaN，都要给出确定行为；全部抛 ValueError。硬性能：十万长度缓冲上连续一千次 best_point 总耗时不超过 300 毫秒；朴素做法对全缓冲互相关，必然超时。结构性要求：必须维护「候选窗内点积累加」，只在窗内计算，不得对全缓冲做互相关。"""


class TempLoop:
    """循环点找不准会咔哒，要在候选窗口里按相似度挑最优点并给接缝误差。构造参数 window 为正整数搜索窗，min_gap 为正整数最小间距，否则抛 ValueError。best_point(buffer, seg_len) 返回最优切点；score(buffer, idx) 返回归一化相似度；seam_error(buffer, idx) 返回接缝误差；match(a, b) 返回最佳位移。边界：window 为 0、min_gap 为 0、buffer 过短、样本 NaN，都要给出确定行为；全部抛 ValueError。硬性能：十万长度缓冲上连续一千次 best_point 总耗时不超过 300 毫秒；朴素做法对全缓冲互相关，必然超时。结构性要求：必须维护「候选窗内点积累加」，只在窗内计算，不得对全缓冲做互相关。"""

    def __init__(self, window, min_gap):
        """构造"""
        raise NotImplementedError

    def best_point(self, buffer, seg_len):
        """最优切点"""
        raise NotImplementedError

    def score(self, buffer, idx):
        """相似度"""
        raise NotImplementedError

    def seam_error(self, buffer, idx):
        """接缝误差"""
        raise NotImplementedError

    def match(self, a, b):
        """最佳位移"""
        raise NotImplementedError

