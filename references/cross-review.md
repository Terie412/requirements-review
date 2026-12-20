# 退款金额算错了，账为什么还能对上

在一次转写实验里，我们故意给会议室退款规则留了两处错误。[初稿](../assets/examples/cancel.req)的三条验收例子都能通过，连“退款加手续费等于实付金额”这个条件也一直成立。

原因很简单。先把手续费算出来，再把余款退给客户。只要两笔钱加起来没变，哪怕多收了手续费，账也能对上。

## 把初稿交给没参与转写的人

从 Skill 根目录运行下面的命令，可以得到这次练习用的材料。若输出文件已存在，换一个文件名。

```bash
python scripts/review.py pack cancel --source assets/examples/cancel_draft.txt --out meeting-review.txt
```

包里有[原始需求](../assets/examples/cancel_draft.txt)、候选规格和阅读说明。复现实验时，让对方只看这些材料。看过本文的读者已经知道错误和退款有关，再去复核，得到的结果就不适合用来评估独立发现问题的能力。

我们在一次独立上下文的 AI 复核中得到了下面两组输入。

| 场景 | 原话的要求 | 初稿结果 | 原因 |
| --- | --- | --- | --- |
| 客户提前 30 分钟取消，实付 100 元 | 全退 100 元 | 退 80 元 | R1 把“至少 30 分钟”写成了大于 30 |
| 客户提前 15 分钟取消，实付 101 元 | 扣 20 元，退 81 元 | 扣 21 元，退 80 元 | R2 先加 4 再整除 5，使有零头的手续费向上取整 |

三个旧例子有个共同点，实付金额都是 100 元。100 能被 5 整除，向上取整和向下取整的结果恰好相同。换成 101 元才看出差别。再把实付金额降到 1 元，客户会被收走全部费用。

我更愿意把这次发现解释为验收例子选得不够好。一个构造出来的案例，说明了换一组输入的价值，还不足以估计 AI 在真实项目中能发现多少转写错误。

## 把争议变成以后能重复检查的例子

[修正版](../assets/examples/cancel_fixed.req)按原文把 R1 改为 `提前时间 >= 30`，把 R2 的收费分支改为 `实付 // 5`。原来的 E1 到 E3 保留，新增的 E4 到 E6 分别检查上述三个场景。

```bash
python scripts/review.py check cancel
python scripts/review.py ask cancel 申请人=客户 提前时间=30 实付=100
python scripts/review.py ask cancel_fixed 申请人=客户 提前时间=30 实付=100
python scripts/review.py ask cancel_fixed 申请人=客户 提前时间=15 实付=101
python scripts/review.py diff cancel cancel_fixed
python scripts/review.py regress cancel cancel_fixed
python scripts/review.py regress cancel_fixed cancel
```

最后两条命令用的是同一对文件，顺序相反，结果也相反。

- `regress cancel cancel_fixed` 用初稿的要求检查修正版。老例子没有覆盖那两处错误，所以全都通过。
- `regress cancel_fixed cancel` 模拟一次回退。即使连新增的三个例子也一起删掉，工具仍会从修正版取出它们，重新发现这两处错误。

## 复核记录能说明什么

转写错误还有一种更难发现的形式。整条要求都没写进规格，求解器连要查哪个字段都不知道。

`pack --source` 给原文和相关规格生成材料编号。复核者把原文行号和条款编号一一对应，`audit --source 原文 --review 复核记录` 可以列出没人回应的行、没人核对的条款和复核者提出的分歧。原文或规格改变后，旧记录不再匹配。

一行原文里可能藏着两条要求。即使每一行都有引用，第二条也可能被漏掉。下一篇[寄存柜案例](review-quality.md)里，开柜判定写得很完整，却漏掉了整条提醒次数的要求。
