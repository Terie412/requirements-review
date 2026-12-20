# 从取件码的第 30 分钟看验收遗漏

一组测试检查了收件人第 29 分钟能开柜、第 31 分钟不能开柜。两条测试都通过。后来有人把 `已过 <= 30` 改成 `已过 < 30`，两条测试还是通过。

仓库里的[寄存柜规格](../assets/examples/delivery.req)用来复现这个问题。以下命令从 Skill 根目录执行，不会改动原文件。建议先跑完下面三条，再看后面的解释。

```bash
python scripts/review.py check delivery
python scripts/review.py coverage delivery
python scripts/review.py mutate delivery --kind boundary
```

## 已经测过成功和失败，为什么还会漏掉等号

`check` 没有发现条款冲突。`coverage` 显示“可以开柜”这个字段既测过真也测过假，但边界测试少了一项。`mutate` 在内存里把 D3 的 `<=` 换成 `<`，现有的三条验收例子没有一条失败。

| 收件人本人持正确取件码 | 原规则 | 改掉等号后 | 现有验收 |
| --- | --- | --- | --- |
| 第 29 分钟 | 可以 | 可以 | D4 |
| 第 30 分钟 | 可以 | 不可以 | 缺失 |
| 第 31 分钟 | 不可以 | 不可以 | D5 |

D6 检查的是其他人拿到取件码的情况，和这次时间变化无关。

看到第 30 分钟的差异以后，还要查[原文](../assets/examples/delivery_source.txt)。它明确规定“第 30 分钟仍有效”，因此下面这个验收例子有充分依据。如果原文只写了“约半小时”，直接照着当前公式补测试，就可能把一个没人决定过的细节固定下来。

```text
case D7
    given 是本人=true, 已过=30
    expect 可以开柜=true
```

这里先不把 D7 写进示例文件，留着这个缺口，方便复现下一步。

## 另一组人的测试已经覆盖了这个边界

```bash
python scripts/review.py mutate delivery --kind boundary --index assets/examples/review_lab.list
```

[人工取件模块](../assets/examples/pickup.req)规定，只有收件人的取件码失效后，才需要人工核验。这个模块的验收例 P3 要求本人在第 30 分钟仍然可以自助取件。

两次 `mutate` 做了完全相同的修改。第二次多给了一份[入口清单](../assets/examples/review_lab.list)，检查器沿引用关系找到了 P3。这次把等号去掉，系统会让收件人转人工，P3 随即失败。

如果只看开柜模块，可以说它自己的验收漏了第 30 分钟。如果判断整个项目有没有能力发现这次错误，还得算上人工取件模块。这是我们后来给变异测试加上引用关系检查的原因。

## 另一种遗漏连变异测试也发现不了

再看原文第三行。它要求每件包裹最多发送三条到期提醒。现有规格根本没有提醒次数这个字段，检查器自然也找不到地方把 3 改成 4。

这是原文复核能帮上忙的地方。可以导出一份复核材料，让没有见过上述结论的复核者只读这份文件，按包内说明交回 JSON。文件名已经存在时请用新名字。

```bash
python scripts/review.py pack delivery --source assets/examples/delivery_source.txt --out locker-review.txt
```

下面使用仓库中[手写的复核记录](../assets/examples/delivery_review.json)演示格式。它没有经过独立 AI 审查，不能用来计算 AI 的检出率。

```bash
python scripts/review.py audit delivery --source assets/examples/delivery_source.txt --review assets/examples/delivery_review.json --json
```

复核者在记录里指出了提醒次数的遗漏。下一步要找的是谁负责发送提醒。若另一份规格已经规定次数，建立引用就够了。若确实没有，才需要新增规则。

| 记录字段 | 用途 |
| --- | --- |
| `digest` | 对应当时的原文和全部相关模块。正文有变动就需要重新核对 |
| `items` | 每项有原文非空行号 `lines`、条款编号 `refs`、判断 `verdict` 和解释 `note`。偏差、遗漏、无依据、待决定的项目还要给出 `scenario`。见[复核格式](../assets/reader.md) |
| `trace.source`、`trace.clauses` | 分别按原文和条款查找复核项，编号从 1 开始 |
| `missingLines`、`missingIds` | 尚未回应的原文行和尚未核对的主模块条款 |
| `findings` | 复核者明确提出的问题。即使每行都有对应编号，仍可能漏掉同一行里的另一条要求 |

这份记录只用于本次评审。批准后，把设计理由和需要长期验证的条件写回规格，改动历史留在版本控制中。

## 变异测试结果的含义

检查器每次只改一个位置，保留原来的输入范围、依据和验收条件。重新解析后，比较行为并检查旧版的验收要求。对于有状态的规格，还会从初态寻找首次能观察到差异的操作。每次试验结束后丢弃修改。

| 报告原文 | 解读 |
| --- | --- |
| 本专题拦住、引用方拦住 | 修改使本模块或其他引用模块的某项检查失败。查看具体条款，判断真实提案是否有意改变它 |
| 有变化未报警 | 同一输入得到了不同的结果，已有验收没有发现。回到原文判断是否需要补例子 |
| 同域未变 | 在能比较的输入中没找到差异。结论只覆盖已建模的范围 |
| 只影响不可达状态 | 单步计算有差异，但从初态走不到。检查初态和事件定义 |
| 未能判定、试改不合法 | 查看原有反例、未决选项、解析错误或预算限制。这些结果不能计作已检出 |

要比较两版检查器，固定基准和修改清单，分别记录检出、漏报、误报和无法判断的情况。补过的旧例要和新样本分开统计。故意改错一个符号的检出比例，不能直接当成真实项目的缺陷检出率。

真正的需求变更有两种常见形式。`change` 用候选文件替换完整模块。`impact` 把一份增量提案加入现有规则。

```bash
python scripts/review.py change fees fees_v2
python scripts/review.py impact pierce
```

手续费例子里，候选版改了费率，也删掉了旧例 T1。单看两份文件都能通过，但拿旧版例子检查新版，实收金额就不对了。穿盾例子里的提案则依赖现行护盾定义，需要用 `impact` 组合后再检查。

如果两版位于不同目录，使用旧版入口清单，例如 `python scripts/review.py change v1/rate.req v2/rate.req --index v1/current.list`。多处没有互相引用的模块同时变更时，逐项比较后还需要对完整候选版联查。字段含义变了，先确认对应关系。

## 规格里的验收和实际测量分开统计

```bash
python scripts/review.py batch delivery assets/examples/delivery_observations.json
python scripts/review.py coverage delivery --observations assets/examples/delivery_observations.json --json
python scripts/review.py coverage reserve
```

[观测文件](../assets/examples/delivery_observations.json)里只有三条记录，测到了一个字段的两种结果。三处边界里只测到两处，少了收件人在第 30 分钟开柜的记录。补 D7 能完善规格，但要证明实际系统在这一刻允许开柜，还得测一次。

不给观测文件时，`coverage` 统计 `case`。如果例子只给了部分输入，所有合法补全都得符合目标和期望，才会计入。提供 `--observations` 后只统计实测。默认只看各入口自己声明的字段，加 `--imports` 才包含引用的部分。汇总多个入口时，共享字段可能被分别计数。

| 指标 | 计入覆盖的条件 |
| --- | --- |
| `fields`、`successors` | 分别核对普通输出和下一步状态。只记录一个字段，不会顺带把推算出来的其他字段也算进去 |
| `boolean`、`booleanFields` | 分别统计布尔输出的真和假。`oneSided` 列出只测到一种结果的字段。只可能有一种结果的字段单列 |
| `conditions` | 对应输出已核对，且规则条件、适用条件或分支中的子条件实际参与了计算。要判断它能否独立影响结果，还要看 `effect` 或变异测试 |
| `boundaries`、`tiers` | 对直接和整数常量比较的输入或状态，找等于阈值及两侧最近的可行值。分档表按每个可取输入计数 |
| `transitions` | 按可达的前后状态组合去重。要给齐前态、事件并核对全部后继字段。报告最多列五条未覆盖迁移的到达方法 |

例如合法时间以 25 毫秒递增，检查 5000 毫秒的边界时会寻找 4975、5000、5025。若只是日志每 25 毫秒取样，规则本身允许更细的时间，就需要同时保留原始边界和[采样结果](targets.md)。

读比例时先看分母。`feasible` 统计有确定答案的可行目标，`covered` 统计已经核对且相符的目标。`infeasible` 可能包含没有可用答案的分支。`unknown`、`complete` 和各入口的错误说明还有哪些范围没有查完。
