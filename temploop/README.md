# temploop

## 题面（可直接粘贴）

循环点找不准会咔哒，要在候选窗口里按相似度挑最优点并给接缝误差。构造参数 window 为正整数搜索窗，min_gap 为正整数最小间距，否则抛 ValueError。best_point(buffer, seg_len) 返回最优切点；score(buffer, idx) 返回归一化相似度；seam_error(buffer, idx) 返回接缝误差；match(a, b) 返回最佳位移。边界：window 为 0、min_gap 为 0、buffer 过短、样本 NaN，都要给出确定行为；全部抛 ValueError。硬性能：十万长度缓冲上连续一千次 best_point 总耗时不超过 300 毫秒；朴素做法对全缓冲互相关，必然超时。结构性要求：必须维护「候选窗内点积累加」，只在窗内计算，不得对全缓冲做互相关。 工作目录为仓库内的 temploop/。 验收：cd temploop && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd temploop && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：音视频处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
