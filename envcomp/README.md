# envcomp

## 题面（可直接粘贴）

包络跟随后面一般还串一级压缩：两级串联时增益是相乘关系，不能只算一级。构造参数 attack 与 release 为正有限数（attack 小于 release），hold 为非负整数，ratio 为不小于 1 的有限数，否则抛 ValueError。push(block) 返回处理后样本；value() 返回包络；hold_left() 返回剩余保持帧数；gain() 返回串联后的总增益；reduced() 返回累计压缩量。边界：attack 为 0、attack 不小于 release、hold 为负、ratio 小于 1、样本 NaN、空 block，都要给出确定行为；其中前四类抛 ValueError，空 block 返回空列表。硬性能：一百万个样本 push 总耗时不超过 300 毫秒；朴素做法缓存整段历史，必然超时。结构性要求：必须维护「包络 + 剩余保持帧 + 压缩增益」三个状态，每样本常数次乘加。领域约束：输出必须等于输入乘 gain()，且 gain 不得超过 1（只压不放），hold 未用尽时包络不得下降。 工作目录为仓库内的 envcomp/。 验收：cd envcomp && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd envcomp && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：音视频处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
