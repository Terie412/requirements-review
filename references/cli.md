# 命令行手册

[review.py](../scripts/review.py) 可以独立运行，无需游戏工程或模型服务。下文的命令都从 Skill 根目录执行。第一次用可以从[三秒重试](guide.zh.md)开始，评审完整变更可以跟着[穿盾案例](walkthrough.md)操作。

## 安装与第一次检查

使用 Python 3.11 或更高版本。下面三条命令只用标准库。

```bash
python scripts/review.py list
python scripts/review.py validate shield
python scripts/review.py ask shield 伤害类型=真实 护盾类型=实盾
```

`list` 列出内置示例。`validate` 读取 `shield.req` 和它的依赖，核对名称、语法、单位、类型和引用。`ask` 计算一次受击，返回输入、结果和命中的条款。它要求给齐输入、当前状态以及待选解释或候选值。布尔值可写 `true`、`false` 或“是”“否”。

`batch`、`finite` 和 `pack` 也只用标准库。其余分析需要 Z3、Hypothesis 和 sortedcontainers。依赖版本见 [requirements.txt](../scripts/requirements.txt)。

```bash
python -m pip install --target .deps -r scripts/requirements.txt
python scripts/review.py check welcome
```

脚本优先读取 Skill 根目录下的 `.deps`，也可以在虚拟环境中安装依赖。检查器运行时不联网，不会写回现行规格。`pack --out` 可以新建复核包文件。

## 文件名与入口清单

| 参数 | 解析规则 |
| --- | --- |
| `shield` | 不带扩展名的英文短名指向[内置示例](../assets/examples)，不在当前项目搜索同名文件 |
| `dir/name.req` | 项目规格。按[模块规则](dsl.md)在文件所在目录解析依赖 |
| `review.txt` | `pack` 生成的 UTF-8 复核包。最后一个模块是主模块，缺失依赖时不会回磁盘补读。普通草稿不能直接拿来求解 |
| `current.list` | 每行一个入口模块名，省略扩展名。忽略空行及 `#` 后的内容。[示例清单](../assets/examples/current.list)只列现行入口，不必重复列出被引用的模块 |

从其他工作目录运行时，给脚本和项目文件传入正确路径。下面这条命令中的路径需要替换为实际位置。

```text
python "/path/to/requirements-review/scripts/review.py" impact "specs/proposal.req" --index "specs/current.list"
```

## 命令索引

| 操作 | 命令 | 结果 |
| --- | --- | --- |
| 查看样例 | `list` | 随附的示例名和标题 |
| 检查写法 | `validate FILE` | 语法和类型错误，不检验业务含义 |
| 计算一例 | `ask FILE 字段=值 ...` | 这一步的结果和条款，无法单独证明前态可达 |
| 批量计算 | `batch FILE RECORDS` | 按记录原顺序输出 JSON，可对照实测 |
| 单步枚举 | `finite FILE` | 最多 60,000 组输入，不查历史路径、影响关系或整个候选集合 |
| 检查规格 | `check FILE` | 冲突、遗漏、数值约束、验收和适用的状态检查 |
| 准备独立复核 | `pack FILE [--source 原文] [--out 新文件.txt]` | 原文、阅读说明和展开后的规格 |
| 核对编写与复核记录 | `audit FILE [--source 原文] [--review 记录]` | 范围与单位提示、缺少的引用和复核分歧 |
| 检查实现条件 | `feasible FILE --profile TOML [--catalog TOML]` | 信息、时间、连续决策及目标设备的限制 |
| 增量提案 | `impact PROPOSAL [--index LIST]` | 把提案加入相关入口，列出依赖和新增问题 |
| 整体替换 | `change OLD NEW [--index LIST]` | 用新模块替换旧模块后各入口的差异和回归 |
| 比较行为 | `diff V1 V2` | 输入范围的变化和能使输出不同的输入 |
| 回归验证 | `regress V1 V2` | 旧版验收例和性质在新版上是否仍成立，包括已被删除的验收 |
| 变异测试 | `mutate FILE` | 修改一处规则后，行为有无变化，已有验收能否发现 |
| 覆盖分析 | `coverage FILE [--observations RECORDS]` | 验收例子或实测记录已经覆盖的目标，以及缺少的输入 |

## 语言和 JSON 输出

```bash
python scripts/review.py --lang en check assets/languages/en/retry.req
python scripts/review.py --lang ja check assets/languages/ja/conflict.req
python scripts/review.py --lang ko pack assets/languages/ko/retry.req --source assets/languages/ko/source.txt
python scripts/review.py --lang zh check assets/languages/ja/retry.req
```

`--lang` 可放在命令前后。默认 `zh`。`en`、`ja`、`ko` 分别生成英文、日文、韩文摘要和复核说明。最后一条命令用中文解释日文规格，项目标识符、原文和材料编号保持不变。

程序调用时用 `--json` 读取完整证据。`ask`、`finite`、`check`、`impact`、`diff`、`regress`、`change`、`mutate`、`coverage`、`feasible` 和 `audit` 支持该选项。`batch` 默认输出 JSON。机器字段、部分状态和诊断仍保留中文。

```bash
python scripts/review.py --lang en ask assets/languages/ja/retry.req 経過時間=3 付与できた=false --json
```

## 规则检查与版本比较

```bash
python scripts/review.py validate shield
python scripts/review.py ask shield 伤害类型=真实 护盾类型=实盾
python scripts/review.py finite conflict
python scripts/review.py check deadline --fast
python scripts/review.py check double_spend --depth 2 --samples 80 --seed 27
python scripts/review.py impact pierce --index assets/examples/current.list
python scripts/review.py diff after_hit change --json
python scripts/review.py regress fees fees_v2 --strict
```

最后一条命令故意触发回归，严格模式下退出码为 2。

### check 的搜索范围

| 参数 | 默认值 | 作用 |
| --- | --- | --- |
| `--fast` | 关闭 | 跳过定向边界抽样和性质测试，保留精确检查 |
| `--depth` | 6 | 有界求解深度，0 到 100。不改变显式状态搜索的范围 |
| `--samples` | 80 | 每种抽样的预算，1 到 10,000。过滤、缩减和重复尝试会影响实际执行次数 |
| `--seed` | 27 | 抽样随机种子，复现问题时和预算一起记录 |

先看 `status` 和 `issues`。`questions`、`assumptions`、`readings`、`effects` 分别记录待答问题、假设、可行解释和输入影响。涉及状态时，`smt.issues` 中的前态可能从初态走不到。结合 `temporal.failures` 和有界路径再判断玩家能否遇到。

### impact 和 change 的输入区别

`pierce` 引用旧护盾并追加改动，用 `impact`。两份各自完整的旧版和新版模块用 `change`。它们可以放在不同目录。根模块名不同时，`change` 把新根当作旧根的替换版本。若新文件直接引用旧文件，使用 `impact`。

更改共享依赖也会影响其他入口。`change` 的 `linked` 里有引用路径 `paths`、差异 `delta`、回归 `regression` 和未能比较的原因 `unresolved`。入口无法重建时，不能得出两版等价的结论。

`--index` 指定基准版入口清单。未指定时，内置示例使用随附清单，项目文件查同目录的 `current.list`。清单内的模块相对清单所在目录读取。两处的同名基准必须一致。`change` 和 `mutate` 没有清单时只检查已给材料，报告 `indexed=false`。试玩清单和现行清单请分开。

### diff 和 regress 的比较方向

`diff after_hit change` 中的 `change` 是[示例文件名](../assets/examples/change.req)，代表合并提案后的完整受击流程。`diff` 逐项比较共同输入下的输出，并单列某一版独有的输入。`regress` 则把 V1 的验收条件拿到两版分别检查。把命令里的两个文件对调，验证的要求也会随之改变。

比较需要能对应的输入和状态，包括名称、类型、值域及初态。候选集合另查。字段被删除、类型改变或条款编号另作他用时，先确认映射关系。回归按各版自己的输入约束计算，范围变化单列。

## 实现条件和采样间隔

```bash
python scripts/review.py feasible assets/feasibility/click.req --profile assets/feasibility/click.toml --json
python scripts/review.py feasible assets/feasibility/window.req --profile assets/feasibility/window.toml --catalog assets/feasibility/devices.toml
python scripts/review.py coverage assets/feasibility/window.req --observations assets/feasibility/timing.json --grid 已过=25000 --json
```

`feasible` 接收单个模块或完整复核包。`--profile` 指定本次检查的 TOML，可重复使用 `--catalog` 引用公共表。详见[信息与时钟](feasibility.md)和[设备与预算](targets.md)。

JSON 中 `spec` 是原规格的快速检查结果，`materials` 记录输入文件及摘要，`checks` 保存可行性分析。`result` 的 `pass`、`blocked`、`unknown` 描述给定条件下的技术结论。退出策略使用 `status`。因此基于假设算出的可行方案仍可能返回“有待确认项”。设备不支持、缺实测和预算超限可以在 `checks[].targets[].paths[].checks` 中区分。

`coverage --grid 字段=步长` 或 `--grid 字段=步长@余数` 按字段原有单位定义采样时点。多个参数取交集。仅限单个无状态模块，需提供观测，不能带待选解释或候选集合。`summary` 和 `differences` 仍是原始结果。`sampling.summary`、`sampling.topic.goals` 和 `sampling.excluded` 单列采样范围与排除的记录。

## 原文复核、变异测试和观测

以下命令使用[寄存柜案例](review-quality.md)。

```bash
python scripts/review.py audit delivery --source assets/examples/delivery_source.txt --review assets/examples/delivery_review.json --json
python scripts/review.py change fees fees_v2 --json
python scripts/review.py mutate delivery --kind boundary --index assets/examples/review_lab.list
python scripts/review.py mutate levels --kind number --rule J2 --step 1 --limit 6 --json
python scripts/review.py coverage delivery --observations assets/examples/delivery_observations.json
python scripts/review.py coverage assets/examples/review_lab.list --json
python scripts/review.py batch delivery assets/examples/delivery_observations.json
```

### pack 和 audit

`pack` 默认输出到终端。`--out` 只接受尚不存在的 `.txt` 文件。`--source` 把原文作为 JSON 字符串放进材料，求解器仍只读取正式条款。重新打包时需要再次提供原文。

`audit --source` 列出需要核对的原文行和条款。`--review` 接收按[复核格式](../assets/reader.md)填写的 JSON。`verdict` 可以使用 `match`、`missing`、`unsupported`、`mismatch`、`decision`、`context`。材料变化后，旧记录不能继续使用。脚本不鉴定复核者身份，也无法判定说明文字是否忠实。

`audit` 还会提示单位和范围问题。对至少有 16 个取值的数值输出，检查器计算单步能确定的最小值和最大值。声明范围的取值数量至少是计算区间的 8 倍时，列入 `wideRanges`。这是复查提示。四种语言中关于单位、正数的文字提示也不会自动改变输入范围。

### mutate 的范围和分页

一次变异只在内存中修改一个位置。单模块默认只改本模块的规则，加 `--imports` 后也修改引入的规则。传入 `.list` 时检查清单和全部依赖，同一共享表达式只改一次。模板中的一处修改会影响所有展开的成员。

| 参数 | 行为 |
| --- | --- |
| `--kind boundary` | 切换大小比较是否包含等号 |
| `--kind number` | 对整数、分档和换算系数加减 `--step`，默认按原单位加减 1 |
| `--kind logic` | 互换等于与不等于、且与或、真与假 |
| `--kind all` | 默认运行以上三类 |
| `--rule R1` | 可重复指定。跨模块同名时写 `--rule module.R1` |
| `--limit`、`--offset` | 每批默认 40 个位置或替换值，最多 10,000，偏移从 0 开始。保持文件和参数不变，下一批沿用 `nextOffset` |

`total` 是计划总数，`examined` 和 `counts` 只统计本批。每个基准先快速检查。变体用 SMT、状态可达性与旧版验收验证，不逐次重复小范围穷举和性质抽样。修改范围限规则、例外、适用条件、分档和实际引用的换算。原文、例子、输入限制与验收含义保持不变，包括和规则共用换算的情形。

`results[].checks` 按入口记录结果。`witness` 给出差异输入或操作路径。无状态的数值变异会先尝试具体输入，再按需精确求解。`comparisonScope` 表示是否逐字段查全。状态回归中可能列出任意前态的差异，判断能否实际触发时以可达检查为准。需要完整对比时另跑 `diff`，定稿仍需单独 `check`。

### batch 和 coverage 的记录格式

两条命令都可以用 `.list` 代替单个规格。观测文件是 UTF-8 JSON 数组。

```json
[{"topic":"delivery","given":{"是本人":true,"已过":29},"measured":{"可以开柜":true}}]
```

| 字段 | 含义 |
| --- | --- |
| `topic` | 清单中的入口名，只有一个模块时可省略 |
| `given` | 全部输入、当前状态和指定解释 |
| `measured` | 只写实际测得的输出。`batch` 允许完全省略。缺失字段不要填零 |
| `calculated`、`rules` | 旧日志里的这些值不作为依据，工具会重新计算 |
| `unmeasured` | 结果中没有对应实测值的字段 |

整数用 JSON 整数，布尔值用 `true` 和 `false`，也接受“是”和“否”。枚举直接写标签。字段不适用时用字符串 `"na"`。若枚举本身有“不适用”这一项，`"不适用"` 或 `"结果.不适用"` 表示业务值，其中 `结果` 是枚举类型名。后继写 `next(字段)`，也接受 `后字段`，同一字段只能出现一次。

文件名、字段和枚举支持日文浊音和现代韩文音节的组合或分解形式。原文保留原样。非法输入、未知字段和重复键会导致读取失败。批量计算按输入去重，输出仍按记录顺序排列。比较时分开记录规格未定和实测不符。

`coverage` 默认统计规格中的 `case`，加 `--observations` 后只统计观测。`--imports` 包含引入的字段。状态覆盖从初态遍历，超出预算时标记为未完成。待选解释和合规候选需要另外检查。

## 退出码

| 退出码 | 含义 |
| --- | --- |
| 0 | 命令运行完成。默认模式可能含反例。diff 报告变化也会正常退出 |
| 1 | 解析、文件、依赖、结构映射或求解失败，不得声称检查通过 |
| 2 | check、impact、regress、change、mutate、coverage、feasible、audit 使用 `--strict` 后有反例、待确认、未完成或没有已声明的关联。finite 超预算也会返回 2。命令参数填写错误时先看提示 |

自动化调用时，普通模式的 0 只说明命令执行完成。`batch` 需要单独读取 `differences`。变异计划只完成一部分、基准未决、缺少清单或发现验收遗漏时，`mutate --strict` 不会通过。

## 检查 Skill 自身

```bash
python -m unittest discover -s tests -t . -v
```

部分内置规格故意留有错误。测试会核对工具能否找到这些错误，不需要启动游戏。
