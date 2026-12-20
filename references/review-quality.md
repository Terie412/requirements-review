# 改错以后，哪条承诺能拦住它？

这是一份可以在 Skill 根目录复验的例子。候选规格写明收件人能在第 30 分钟开柜。团队已经测过第 29 和 31 分钟。下一次有人动了等号，哪个检查会发现？

## 第一步，复核者先看原话

原始需求在 [delivery_source.txt](../assets/examples/delivery_source.txt)，候选条款在 [delivery.req](../assets/examples/delivery.req)。交叉审查用独立的材料。不要把本文或后面的分析记录交给复核者。

```bash
python scripts/review.py pack delivery --source assets/examples/delivery_source.txt --out locker-review.txt
```

如需机器核对复核记录，请复核者只读审查包，按包内读法返回结构化 JSON。对方先按主张拆解原话，检查每条是否落实，再逐条反查规则、假设和例子的来处。正文变化后请重新打包。没有授权或独立上下文时，明确说已完成自查或仅准备了材料。

下面的 [delivery_review.json](../assets/examples/delivery_review.json) 是**手写的格式示例**。实际评审中，换成复核者本次交回的结果。

```bash
python scripts/review.py audit delivery --source assets/examples/delivery_source.txt --review assets/examples/delivery_review.json --json
```

原文第三行规定每件包裹最多提醒三次。现有条款完整描述了开柜资格，却没有说明第四次提醒怎么办。应先找是否由别的专题负责，确认后再决定补哪里。

- `digest` 绑定原文和所有相关模块的内容。`items` 每项给出原文非空行号 `lines`、条款编号 `refs`、判断 `verdict`、解释 `note`。偏差、遗漏、无依据和待裁决还要有 `scenario`，指出能区分两种答案的场景。字段格式见[读法](../assets/reader.md)。
- `trace.source` 和 `trace.clauses` 分别按原文与条款查找复核项，`items` 中的编号从 1 起算。`missingLines`、`missingIds` 表示无人核对的原文行和**主模块**条款。`findings` 是复核者实际提出的问题。同一行可能包含多项要求。编号都有回应也不能证明语义完整或作者独立。
- 复核记录只服务这次评审。批准后，结论、理由和长期验收例写回规格。版本变化交给版本控制，不需要再维护另一份场景文档。

## 第二步，先看规格已有的保护

```bash
python scripts/review.py check delivery
python scripts/review.py coverage delivery
python scripts/review.py mutate delivery --kind boundary
```

候选规格内没有冲突。例子测过开柜的两种结果，唯独没测第 30 分钟。`mutate` 在内存中将 D3 的 `<=30` 改为 `<30`，保持原来的例子不动。输入同样是本人、第 30 分钟，结果从能开柜变为不能开柜。本专题不会报警。

原话已经明确“第 30 分钟仍有效”。可以把这一条补入正式验收。若原话只说“约半小时”，就先问哪一种解释才是决定，不能把当前公式算出的值直接抄成验收依据。

```text
case D7
    given 是本人=true, 已过=30
    expect 可以开柜=true
```

## 第三步，沿引用找到保护它的其他需求

```bash
python scripts/review.py mutate delivery --kind boundary --index assets/examples/review_lab.list
```

[人工核验](../assets/examples/pickup.req)引用了同一条开柜判断。P3 规定第 30 分钟不需要人工核验。带上[该项目的入口清单](../assets/examples/review_lab.list)后，原来没有报警的试改被 P3 拦住。这也提醒团队，在加验收例之前先看其他入口是否已经有明确的约定。

真正评审变更时，增量提案用 `impact`。如果两份文件分别是完整的旧版和候选版，使用 `change`。下面的两份手续费规格各自检查都能满足自己的要求。候选版改了费率，同时删掉了旧例子。用旧承诺核对才能看见 T1 会失效。

```bash
python scripts/review.py change fees fees_v2
python scripts/review.py impact pierce
```

对两个独立的项目目录，使用旧版的清单。例如 `python scripts/review.py change v1/rate.req v2/rate.req --index v1/current.list`。工具会在内存里把变更放进每一个显式使用方，包括多层引用。若一个提案改变多个互不引用的模块，逐项检查以后还要对完整候选目录联查。两边的输入和状态含义变了，需要先由人确认映射，不能自动把同名字段当成同义。

## 第四步，读懂变异结果

每次试改一个源码位置。保留定义域、限定、原始依据和验收条款，重新解析。对干净或带假设的基准，分别检查候选、比较结果、复查冻结的旧承诺。状态题还从初态找最早可见的分歧。每次试改彼此隔离，检查器不写回原始文件。

| 结果 | 应当怎么处理 |
| --- | --- |
| 本专题拦住、引用方拦住 | 看违反了哪个例子、保证、范围或目标。若提案有意改变它，仍需要人批准 |
| 有变化未报警 | 按相同输入比较两种结果。原话已经明确就补相应的范围、保证或例子。原话没定就请负责人选择 |
| 同域未变 | 在已建模的可比较输入中没有找出差异。不能据此推断现实里所有场景都一样 |
| 只影响不可达状态 | 任意前态的差异无法从初态走到。先复核初态和事件模型 |
| 未能判定、试改不合法 | 单列原有反例、待定、候选口径、解析不合法、求解或状态预算不足。不能计作验收成功 |

不要把某次故意植入的错误的检出比例直接当作生产检出率。对照改进前后效果，先固定基准、未知的新样本与正确对照。完整保留试改清单、未决数、误报、需要人判断的数量和审批理由。已知漏项复测与下一批新样本分开统计。对自然语言转写另做盲审，特别测试规则和例子一起写错、整项条件没入规格的情形。

## 第五步，检查实际观测覆盖了什么

```bash
python scripts/review.py batch delivery assets/examples/delivery_observations.json
python scripts/review.py coverage delivery --observations assets/examples/delivery_observations.json --json
python scripts/review.py coverage reserve
```

[观测示例](../assets/examples/delivery_observations.json)只有三个样本。它核对了一个字段、两种判断结果，边界只覆盖三处中的两处。少的是本人在第 30 分钟开柜。可以据此补一个新的真实观测，不要把求解器生成的示例当成已经跑过的游戏记录。

- `fields` 是直接声明的结论，`successors` 是后继状态字段。`boolean` 按普通判断结论的“是”和“否”分别计算。一个字段被观察过不说明两面都被观察过。`booleanFields` 按字段统计，`oneSided` 在各专题给出只测到一面的字段和缺少的答案。只有一种结果可行时单列，不把另一面算成缺口。
- `conditions` 区分规则条件、如果分支、适用范围、可执行的子条件及其真假。只在相应结果已核对、该条件按表达式确实被求值时计入。它不保证每个条件都能独立改变结果。需要检验因果时使用“影响”和试改。
- `boundaries` 统计直接与整数常量比较的输入或状态。查恰好相等、两侧最近的可行值。允许的时间若以 25 毫秒为步长，就会找 4975、5000、5025，超出声明范围的点单列。`tiers` 给分档表每个能取到的输入单独计数。
- `transitions` 按可达前态和后态的组合去重。样本必须给齐前态、事件并核对全部后继状态。只测当次结果、依赖模拟器补出后态或把多条互不相干的记录连起来，都不能证明这条真实操作路径跑过了。输出提供最多五条未覆盖迁移的到达方法。
- 没给观测文件时用 `case`，只给出部分输入的例子，只有在所有合法补全都能保证该目标与答案时才计入。给了观测后两类证据不混算。统计只针对该入口声明的内容，查引入字段要用 `--imports`。按清单汇总时，同一共享字段可能被多个入口分别统计。
- `covered` 表示已核对且相符，`feasible` 表示存在确定答案的目标。`infeasible` 包含没有可用答案的分支。检查相应的未决字段和原始规则。`unknown`、`complete` 和各入口的错误会显示未完成的范围。未覆盖是提问的起点，不直接代表一个故障。
