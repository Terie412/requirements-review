# 需求评审入门

[English](guide.en.md)　·　[日本語](guide.ja.md)　·　[한국어](guide.ko.md)

[返回中文首页](../README.md) · [复核读法](../assets/reader.md)

一份项目只维护一套生效的规格。业务名、单位和设计意图沿用项目术语。新建项目默认跟随原始需求的语言。评审时按提问者希望的语言解释结果，引用条款时保留原名和编号，方便回到规格定位。

## 用三秒重试的例子试一次

[这份规格](../assets/languages/zh/retry.req)约定奖励发放失败后，满三秒才能重试。先看第二秒和第三秒的结果，再加一条“失败后立即允许重试”的提案。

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

在 Skill 根目录使用 Python 3.11 或更新版本运行。需要求解器时先执行 `python -m pip install --target .deps -r scripts/requirements.txt`。

```bash
python scripts/review.py --lang zh check assets/languages/zh/retry.req --strict
python scripts/review.py --lang zh ask assets/languages/zh/retry.req 已等待=3 发放成功=false
python scripts/review.py --lang zh check assets/languages/zh/conflict.req --fast
python scripts/review.py --lang zh pack assets/languages/zh/retry.req --source assets/languages/zh/source.txt
```

发放失败后，R1 在第二秒拒绝重试，到第三秒才放行。[提案](../assets/languages/zh/conflict.req)里的 R2 允许立即重试。检查器给出一个反例，发放刚失败、等待时间为零时，R1 禁止，R2 允许。负责人需要决定是否保留等待时间。[带状态的例子](../assets/languages/zh/claim.req)还检查了倒计时和重复领取。

日文浊音和韩文音节有时看上去一样，文件里的编码却不同。检查器会合并名称中的组合字符，遇到重名会报错。正文里的引号内容保持原样。英文字段避免使用 `class` 等保留字，可改用 `playerClass`。

## 从原话到评审结果

1. 先确认谁在什么情况下得到什么结果。写清顺序、单位、舍入和例外。用 `intent` 写意图，`fact` 记依据，`assume` 记待确认的假设。注意区分“只有……才”和“只要……就”。
2. 按 [DSL 语法](dsl.md)写 UTF-8 的 `.req` 文件。顶层语句从首列开始，续行缩进，说明用 JSON 双引号。模块用 `spec` 声明，公共定义从同目录 `import`。业务名称可以用中文、英文、假名或韩文，语法符号使用半角。
3. 标明输入、状态、输出与取值范围，给每条规则分配稳定编号并标注依据。用 `constraint` 限制合法输入，用 `applies` 说明何时适用。区分不适用的 `na` 和未确定。给边界前后和边界本身写 `case`。状态变化写成 `next(剩余秒数)`。
4. 用 `pack --source` 制作复核包。独立复核时只提供包内材料，双向核对原文和条款。无法独立时注明自查。拿到结果后用 `audit --source original.txt --review review.json` 检查材料编号和引用。
5. 用 `validate`、`ask`、`check` 看结构、具体输入和冲突。用 `feasible --profile` 配合可选的 `--catalog` 检查时限和每类必选设备的能力。缺证据的地方保留为未知。能力条件独立写在 TOML 中。
6. 用 `diff`、`impact`、`change` 和 `regress` 看变更影响，用 `mutate` 和 `coverage` 找验收缺口。观测 JSON 使用布尔值、`na` 和 `next(剩余秒数)` 等字段。列出具体后果、反例和可选方案，获准后才更新现行规格。

`--lang zh` 指定中文摘要与复核说明，原文和字段保持不变。需要完整证据时查看支持 `--json` 的命令和 `batch`。退出码 1 表示输入或执行错误，使用 `--strict` 时 2 表示有问题或仍待确认。通过只代表已建模的范围。更多用法见[命令手册](cli.md)。
