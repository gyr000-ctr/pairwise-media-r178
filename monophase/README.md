# monophase

## 题面（可直接粘贴）

两轨有时差时相关度会被低估：必须先搜位移补偿，再算相关。构造参数 block 为正整数统计块长，max_lag 为非负整数，否则抛 ValueError。analyze(left, right) 返回补偿后逐块相关度；best_lag() 返回最佳位移；risk() 返回负相关块占比；mono(left, right) 返回折单。边界：block 为 0、max_lag 为负、长度不等、样本 NaN、空输入，都要给出确定行为；其中前三类抛 ValueError，空输入返回空列表。硬性能：一百万个样本、max_lag 为 8 时 analyze 一次总耗时不超过 300 毫秒；朴素做法逐块再逐位移全量重算，必然超时。结构性要求：必须维护「逐块能量/点积累加器 + 位移分数表」，每块只遍历一次样本、每个位移只做一次增量更新。领域约束：best_lag 必须是使总相关度最大的位移，且 analyze 的结果必须是在该位移补偿后算出的。 工作目录为仓库内的 monophase/。 验收：cd monophase && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd monophase && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：音视频处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
