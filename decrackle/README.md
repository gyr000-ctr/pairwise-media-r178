# decrackle

## 题面（可直接粘贴）

去咔哒只替换孤立异常样本，正常样本必须逐位保留。构造参数 spread 为正有限数异常倍数，否则抛 ValueError。clean(block) 返回修复结果；detected() 返回替换下标；residual() 返回替换前后绝对均值；count() 返回累计替换数。边界：spread 为 0、样本 NaN、空 block、全零输入，都要给出确定行为；其中前两者抛 ValueError，空 block 返回空列表。硬性能：一百万个样本 clean 一次总耗时不超过 300 毫秒；朴素做法整块两次遍历，必然超时。结构性要求：必须维护「上一/下一邻样本」滑动窗，判定只看相邻两样本，单趟扫描。 工作目录为仓库内的 decrackle/。 验收：cd decrackle && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd decrackle && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：音视频处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
