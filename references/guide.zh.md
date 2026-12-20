# 需求评审入门

[English](guide.en.md)　·　[日本語](guide.ja.md)　·　[한국어](guide.ko.md)

[返回中文首页](../README.md) · [复核读法](../assets/reader.md)

有一条领奖规则，奖励发放失败，等满三秒才能再领。现在有人提议，发放失败就立即允许重试。

两句话放在一起，很容易看出分歧。我们用这个例子熟悉一次评审，重点看检查器怎样指出分歧发生的条件，以及接下来需要向提案人确认什么。

## 先读懂现行规则

打开 [retry.req](../assets/languages/zh/retry.req)。这个文件只考虑发放后的前五秒，时间以整秒计。

```req
spec "领取失败后能否重试"
intent "发放失败不应消耗当天的领取机会。"
fact F1 "发放失败且已等待至少三秒时允许重试，其他情况禁止重试。"

unit 秒
input 已等待 : 秒[0..5]
input 发放成功 : bool
output 允许重试 : bool

rule R1 [F1]
    允许重试 = !发放成功 && 已等待 >= 3

case E1 given 已等待=2, 发放成功=false expect 允许重试=false
case E2 given 已等待=3, 发放成功=false expect 允许重试=true
case E3 given 发放成功=true expect 允许重试=false
```

`intent` 记下设计理由。只看这行，立即重试和等三秒都说得通。真正规定了等待时间的是 `F1`。`R1` 中的 `[F1]` 把公式和它的依据连起来。

`!发放成功` 表示发放失败，`&&` 表示两个条件必须同时满足。`>=` 里的等号决定了第三秒能不能领。E1 和 E2 把这一秒的差别写成了验收例子。E3 没填时间，意味着只要发放成功，在范围内等多久都不能再领。

## 查两次具体的输入

在 Skill 根目录用 Python 3.11 或更高版本运行。`ask` 只用标准库。

```bash
python scripts/review.py --lang zh ask assets/languages/zh/retry.req 已等待=2 发放成功=false
python scripts/review.py --lang zh ask assets/languages/zh/retry.req 已等待=3 发放成功=false
```

第一次会看到 `允许重试` 为“否”，第二次为“是”。两次命中的都是 R1。如果项目里的按钮要到第四秒才亮，先确认你看到的是界面刷新时间，还是系统实际接受下一次请求的时间。

## 把“立即重试”加进来

[提案](../assets/languages/zh/conflict.req)用 `import retry` 引用现行规则，再加上 R2。第一次运行 `check` 前安装依赖。

```bash
python -m pip install --target .deps -r scripts/requirements.txt
python scripts/review.py --lang zh check assets/languages/zh/retry.req --strict
python scripts/review.py --lang zh check assets/languages/zh/conflict.req --fast
```

现行规格通过。检查提案时，报告给出 `发放成功=false`、`已等待=0`。R1 禁止重试，R2 允许。第 1 秒和第 2 秒也有冲突。等到第 3 秒，两条规则同时允许重试，报告里的“同时适用，给出的结果相同”指的就是这种情况。

这时我会带着第 0 秒的结果去问提案人，“发放失败后，是马上允许再次请求，还是马上显示重试按钮，三秒后才能点？”

如果只改显示时间，就保留领取规则，另写按钮的显示条件。如果确实要取消等待，得明确替换旧规则，重新检查 E1，并记录放弃这条验收要求的原因。检查器不会替团队选一个答案。

## 检查一次转写有没有读错原文

```bash
python scripts/review.py --lang zh pack assets/languages/zh/retry.req --source assets/languages/zh/source.txt
```

这条命令把[原文](../assets/languages/zh/source.txt)和规格放进同一个复核包。请未参加转写的人或独立 AI 只看包内材料，确认三秒的边界和成功后禁止重领的条件有没有写对。完整过程见[退款案例](cross-review.md)。

这个小例子每次只判断一次请求。要检查从倒计时开始到领取成功、再次点击会发生什么，接着读[带状态的例子](../assets/languages/zh/claim.req)。实际接入团队项目时，先看[现行需求的整理办法](workflow.md)。

[DSL 语法](dsl.md)列出了文件名、字符和单位的规则。[命令手册](cli.md)解释如何切换报告语言、导出 JSON 和读取退出码。
