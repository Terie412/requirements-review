# 一次独立复核怎样发现规则自查漏掉的错误

这是一个人为构造的会议室退款例子。原文只规定提前时间、取消方、金额和取整。使用 [原稿](../assets/examples/cancel_draft.txt) 与 [候选规格](../assets/examples/cancel.req) 即可复现。

## 先把材料交给没看过结论的复核者

```bash
python scripts/review.py pack cancel --source assets/examples/cancel_draft.txt --out meeting-review.txt
```

只给独立复核者生成的文本及审查任务。不要附本文、修正版、分析器结论或转写者的解释。复核者只读原文、读法和候选规则，逐条给出可以重放的输入。

## 对照观察

初稿的三个例子金额都是 100 元，覆盖了正常取消、临近开始和场地方取消。账目保证要求“手续费加退款等于实付”。它们全部成立。即便如此，仍可能多扣钱。

在一次隔离上下文的试用中，复核者只收到技能入口、读法和该审查包，指出以下两种偏差。

| 场景 | 原话的要求 | 初稿结果 | 原因 |
| --- | --- | --- | --- |
| 客户提前 30 分钟取消，实付 100 元 | 全退 100 元 | 退 80 元 | R1 把“至少 30 分钟”写成了大于 30 |
| 客户提前 15 分钟取消，实付 101 元 | 扣 20 元，退 81 元 | 扣 21 元，退 80 元 | R2 先加 4 再整除 5，使有零头的手续费向上取整 |

同一个取整错误在实付 1 元时会让退款变成零。单看金额守恒无法判定费率或取整是否符合设计。这次试用只涉及一个构造的例子，不能据此推断独立 AI 在实际需求上的准确率。

## 把已经明确的结论保留为验收条件

[修正版](../assets/examples/cancel_fixed.req) 把 R1 修正为 `提前时间 >= 30`，把 R2 的收费分支修正为 `实付 // 5`。保留了 E1 至 E3，并把上述三个场景写为 E4 至 E6。

```bash
python scripts/review.py check cancel
python scripts/review.py ask cancel 申请人=客户 提前时间=30 实付=100
python scripts/review.py ask cancel_fixed 申请人=客户 提前时间=30 实付=100
python scripts/review.py ask cancel_fixed 申请人=客户 提前时间=15 实付=101
python scripts/review.py diff cancel cancel_fixed
python scripts/review.py regress cancel cancel_fixed
python scripts/review.py regress cancel_fixed cancel
```

最后两条命令方向不同。第一条用原来有限的承诺核对修正版，能够通过。第二条模拟以后有人把旧算法带回来，即使新增的验收例一同被删，冻结的 E4 至 E6 仍能指出回归。

## 下一次如何确认复核没有跳过整行需求

需要双向记录时，使用 `pack --source` 生成带材料编号的文本。复核者只收到本包，按其中的结构化格式交回原话行号与条款编号。收到后调用 `audit --source 原文 --review 复核记录`，把未回应的行、未核对的条款和有分歧的判断分开。原文或规格一旦改变，旧记录就不再匹配。看[寄存柜的例子](review-quality.md)可以复验这个过程。
