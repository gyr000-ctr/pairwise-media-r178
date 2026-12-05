# sideknee

## 题面（可直接粘贴）

硬拐点会把压缩痕迹留在门限上：要用软拐点把压缩量在门限附近平滑过渡。构造参数 threshold 为正有限数，ratio 为不小于 1 的有限数，release 为正有限数，knee 为 (0,1] 内有限数，否则抛 ValueError。push(trigger, block) 返回压缩结果；gain() 返回当前增益；reduction_db() 返回衰减分贝；env() 返回触发包络；soft_zone() 返回软拐点区间。边界：threshold 为 0、ratio 小于 1、release 为 0、knee 越界、长度不等，都要给出确定行为；全部抛 ValueError。硬性能：一百万个样本 push 总耗时不超过 300 毫秒；朴素做法整块求最大再统一缩放，必然超时。结构性要求：必须维护「触发包络 + 释放系数 + 拐点映射表」三张结构，每样本常数次运算。领域约束：低于 threshold 时增益必须恒为 1，高于软拐点上沿才进入全比率压缩，中间段必须连续过渡（无跳变）。 工作目录为仓库内的 sideknee/。 验收：cd sideknee && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd sideknee && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：音视频处理
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
