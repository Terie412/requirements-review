# 在用户工程中运行检查器

入口是此 Skill 目录下的 [scripts/review.py](../scripts/review.py)。示例以 Skill 根目录为当前目录。在实际项目中用脚本和规格的完整路径，尤其是目录里有空格时。不要把技能目录当成用户项目，也不要把业务规则写进工具脚本。

## 选择语言

```bash
python scripts/review.py --lang en check assets/languages/en/retry.req
python scripts/review.py --lang ja check assets/languages/ja/conflict.req
python scripts/review.py --lang ko pack assets/languages/ko/retry.req --source assets/languages/ko/source.txt
python scripts/review.py --lang zh check assets/languages/ja/retry.req
```

`--lang` 取 `zh`、`en`、`ja`、`ko`，可写在命令前后。默认中文。选项决定简报和审查包读法，规格里的标识符、原文、规则与材料编号保持不变。英文、日文和韩文生成简报，详细证据用 `--json` 查看。机器接口 `--json`、`batch`、内部诊断和系统报错保留既有字段、代码或原文，部分文字为中文。程序自动化不要依赖本地化简报。

观测中可用 `next(字段)` 指定后继，用 `na` 表示不适用。JSON 判断直接用 `true` 和 `false`。如果枚举本身有“不适用”这一项，观测中可用 `"不适用"` 或 `"结果.不适用"` 表示业务值，用 `"na"` 表示该字段在当前条件下不适用。这里的 `结果` 指枚举类型名。独立复核记录的 `verdict` 也支持固定代码 `match`、`missing`、`unsupported`、`mismatch`、`decision`、`context`。说明和反例随复核者语言。原文范围与单位的审计提示按四种语言的常见说法启发式识别，不会自动变成业务约束。

例如，可用 `python scripts/review.py --lang en ask assets/languages/ja/retry.req 経過時間=3 付与できた=false --json` 取得与中文模式相同的机器结果。跨平台转移时，文件名、字段名和枚举值支持日文浊音与现代韩文音节的组合和分解形式。复核包里的原文不做转换，原文变更后需重新核对材料编号。

## 运行环境

使用 Python 3.11 或更新版本。标准库支持 `list`、`validate`、`ask`、`batch`、`finite`、`pack`。完整分析需要 Z3、Hypothesis 和 sortedcontainers。优先使用已有 Python 环境。缺包时如允许安装，从 Skill 根目录执行以下命令即可将依赖限制在本地。

```bash
python -m pip install --target .deps -r scripts/requirements.txt
python scripts/review.py check welcome
```

也可把 [依赖文件](../scripts/requirements.txt) 安装到项目的虚拟环境。脚本先查 Skill 根目录下的 `.deps`，再查当前解释器环境。若无法安装，报告哪些精确或跨步检查尚未完成，再用标准库命令和人工分析继续。运行脚本本身不访问网络，不调用外部模型，不写现行库。

## 提供什么输入

- **示例**　`shield` 等裸名只指向 [assets/examples](../assets/examples)。运行 `python scripts/review.py list` 查看清单。
- **项目规格**　显式使用 `dir/name.req`。依赖在该文件所在目录解析。入口与被引入文件的名字遵循 [DSL](dsl.md) 规则。
- **审查包**　由 pack 导出的 UTF-8 文本，含所有被引用的规格。读取时不回到磁盘补缺失的模块。包中最后一个模块为主问题。单独一份自然语言文档应先转写，不能拿它当成审查包。
- **目录清单**　每行一个文件基本名，省略扩展名。空行和 `#` 后的内容忽略。列出当前需要维护的入口即可，不必重复登记每个被引用的下级模块。提案、候选版、负面对照不要列为现行。见 [current.list](../assets/examples/current.list)。

## 命令和输出

| 命令 | 读取的内容与给出的证据 |
| --- | --- |
| `validate FILE` | 解析所有依赖并核对名称、结构、单位、表达式类型。通过不说明业务要求成立 |
| `ask FILE 字段=值 ...` | 一组具体输入的结果和命中条款。单点命令中的判断可用 `true`、`false` 或“是”“否”。要给全输入、当前状态、待选口径或候选值。它本身不证明这组状态可达 |
| `audit FILE` | 复查编写质量、核对原话与条款的双向记录 |
| `mutate FILE` | 在内存中逐处试改，区分能报警、有差异未报警、等价、不确定等情况 |
| `feasible FILE --profile BINDING [--catalog TABLE]` | 对照独立的 TOML 检查决定时的信息、时钟、连续应对、必选设备和联合预算 |
| `coverage FILE` | 统计例子或实际观测覆盖了什么，并给出未覆盖的可行输入 |
| `batch FILE RECORDS` | 单次进程内计算一批输入，按原顺序输出 JSON |
| `change V1 V2` | 替换完整模块，自动检查有显式依赖的入口，分别给出差异和回归 |
| `finite FILE` | 标准库逐个枚举单步输入，最多 60000 组。只检查单步问题，不验证所有路径、影响关系或候选集合 |
| `pack FILE [--source 草稿路径] [--out 新文件.txt]` | 展开文件与通用读法。加原话时以 JSON 字符串保存供复核，机器求解只读正式条款。默认输出到终端，写文件时拒绝覆盖。再次打包请重新提供原始草稿 |
| `check FILE` | SMT、可行解释和适用的关系检查，小题另做枚举核对。涉及状态时走可达图及有界路径。普通专题还会做边界或性质抽样 |
| `impact PROPOSAL --index 清单路径` | 按共享模块找到使用者，在内存里合并并比较检查结果。显示新增问题、引用路径和旧承诺的回归结果。不自动合并没有共享定义的专题 |
| `diff V1 V2` | 比较两份完整规格的同名输入和结论。报告条件变化、缺口、输出差异和一组可重放的输入。也列出新增或消失的合法输入 |
| `regress V1 V2` | 冻结 V1 里的例子、保证、存在、影响、始终、可达和终须，分别对 V1、V2 重新核对。包括 V2 改写或删除的项目 |

**增量提案和完整版本不同。** `pierce` 只引入护盾，适合做 `impact`。`change` 还引入完整受击流程，适合和 `after_hit` 做 `diff` 与 `regress`。不要用局部提案直接和完整产品比较。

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

最后一行故意产生回归反例。用用户自己的文件时，命令可以写成 `python "/path/to/requirements-review/scripts/review.py" impact "specs/proposal.req" --index "specs/current.list"`。

- `check --fast` 跳过定向边界抽样和性质生成，保留精确检查。`--depth` 默认 6，可取 0 至 100，仅影响有界求解。`--samples` 默认 80，可取 1 至 10000，控制每种抽样的预算。`--seed` 默认为 27。缩减、过滤、重复探测可能改变实际运行次数。
- `impact` 未给 `--index` 时，内置短名使用示例清单，实际文件使用其所在目录的 current.list。清单中的规格从清单所在目录读取。若两处有同名模块，正文须一致。外部项目绝不默认借用示例清单。
- `diff` 与 `regress` 要求同名同域的输入与状态、相同初态。候选集合需分开核对。回归若遇到旧承诺所依赖字段消失、数据类型变化或编号被挪用，先处理映射。回归检查使用各版本自身的限定，范围改变会单列，不能凭剩余输入都通过就认为等价。
- `ask`、`finite`、`check`、`impact`、`diff`、`regress`、`change`、`mutate`、`coverage`、`feasible` 和 `audit` 支持 `--json`。`feasible` 的专用字段见下节。检查完整性时关注 `status`、`issues`、`questions`、`assumptions`、`readings`、`temporal`、`effects`。有状态时 `smt.issues` 可能包含从起点走不到的状态，先查看 `temporal.failures` 和有界路径。

## 技术可行性与采样边界

```bash
python scripts/review.py feasible assets/feasibility/click.req --profile assets/feasibility/click.toml --json
python scripts/review.py feasible assets/feasibility/window.req --profile assets/feasibility/window.toml --catalog assets/feasibility/devices.toml
python scripts/review.py coverage assets/feasibility/window.req --observations assets/feasibility/timing.json --grid 已过=25000 --json
```

- `feasible` 接受一个专题或完整审查包。必填的 `--profile` 对应本专题，可重复加 `--catalog` 引入项目表。路径均相对当前工作目录或使用绝对路径。只读指定文件。见[决策、策略与时间](feasibility.md)和[设备与证据格式](targets.md)。
- JSON 中 `spec` 是原规格的快速基线，`checks` 是额外检查，`materials` 记录输入文件及摘要。`result` 的 `pass / blocked / unknown` 指在给定条件下是否可行。`status` 用于退出策略，未确认假设下的正例仍待确认。查看 `checks[].targets[].paths[].checks` 才能分辨设备不支持、缺实测和样本超预算。
- `coverage` 加 `--grid 字段=步长` 或 `--grid 字段=步长@余数`，使用该字段原有单位。多个参数取交集。仅用于单个无状态、无待选和无候选集合的专题，须提供观测。原始 `summary` 和 `differences` 保留，另看 `sampling.summary`、`sampling.topic.goals` 与 `sampling.excluded`。用样本编号追踪网格外记录，不得拿新分母覆盖原始结果。

## 复核、试改和覆盖参数

下列示例使用[寄存柜案例](review-quality.md)。用项目文件时请换成实际路径。入口清单使用 `.list`，不会扫描目录中的其他草稿。

```bash
python scripts/review.py audit delivery --source assets/examples/delivery_source.txt --review assets/examples/delivery_review.json --json
python scripts/review.py change fees fees_v2 --json
python scripts/review.py mutate delivery --kind boundary --index assets/examples/review_lab.list
python scripts/review.py mutate levels --kind number --rule J2 --step 1 --limit 6 --json
python scripts/review.py coverage delivery --observations assets/examples/delivery_observations.json
python scripts/review.py coverage assets/examples/review_lab.list --json
python scripts/review.py batch delivery assets/examples/delivery_observations.json
```

### 审查原话和结构

- `audit FILE` 检查本专题的数值输出、单位提示、文字范围和可能保护结论的验收条款。对至少 16 个取值的数值结论，比较声明区间和单步可确定结果的最小到最大值。如果声明可取的值数至少是计算区间的 8 倍，列入 `wideRanges`。这是提醒人核对范围的启发式阈值。标量名称、正数表述也只是文字提示，不能推断业务意图。
- `--source FILE` 列出原文和本专题要反查的条款。`--review FILE` 接收[独立读法](../assets/reader.md)中的 JSON。材料变动会拒绝旧结果，缺失和分歧单列。复核者身份、来源真伪与转写语义不由脚本判定。

### 真实变更与模拟故障

- `change OLD NEW [--index LIST]` 使用完整候选模块对照旧模块。两份文件可以位于不同目录。若根模块名不同，把 NEW 作为旧根的替换版本。若 NEW 引入了 OLD，请改用 `impact`。变更的共享依赖也会向使用方传播。查看 `linked` 中的 `paths`、`delta`、`regression` 与 `unresolved`。入口不能重建、映射不明时请勿报告等价。
- `mutate FILE [--index LIST]` 只改本专题的源语句，加 `--imports` 也试改引入的规则。给 `mutate LIST` 时检查清单及其依赖，同一处共享表达式只改一次，同时查各个入口。不要把候选稿和批准版混入同一张清单。
- 上述两条命令使用所给清单。未给时查旧文件同目录的 `current.list`，内置短名查示例清单。外部包不隐式读取其他目录。没有清单时仅检查已给材料，`indexed=false`。不会自动识别从未显式建立的关系。用 `--index trial.list` 明确评审一张试玩清单时注明它的候选性质。
- `--kind boundary` 只切换大小比较的等号。`number` 对规则中的整数、分档表与换算系数逐个加减 `--step`（默认 1，按原数值单位）。`logic` 交换等于与不等于、且与或、是与否。`all` 默认组合三类。只试改规则、例外、适用、分档与用到的换算。逐个展开的模板按一个源码位置试改，会同时影响它展开的成员。不会修改原文、例子和保证。没有穷举任意改写或多处联动。试改时保留原始限定和验收的含义，即使它们和规则共用换算。每个基准按快速检查核对，变体使用 SMT、可达性和冻结的承诺，不在每次试改中重复小域穷举和性质抽样。对无状态的数值试改，先尝试用具体输入重现一处差异。找不到时仍用精确求解判断。`comparisonScope` 标明是否逐字段查全，完整行为比较请用 `diff`。定稿仍需单独 `check`。
- `--rule R1` 可重复。多个专题有同号规则时使用 `--rule module.R1`。每批默认最多 40 个位置或替换值，`--limit` 可设 1 到 10000。按同样文件、清单和参数用 `--offset` 接着试，初值为零。JSON 的 `total`、`examined`、`nextOffset` 说明本次范围。`counts` 只统计当前批。合并多批前核对版本，不能将跳过的位置算成已查。
- 分类见[试改案例](review-quality.md)。`results[].checks` 保留各入口的路径、检查及旧承诺证据。状态题的 `regression` 可含任意前态的单步观察，明确拦截以可达检查为准。`witness` 给出带输入的差异，跨步时附动作路径。看见超预算、未决和非法试改要单列，不能计作被拦住。

### 观测记录格式

`batch FILE RECORDS` 和 `coverage FILE --observations RECORDS` 也接受入口清单作为 FILE。RECORDS 为 UTF-8 JSON 数组。以下是其中一条。

```json
[{"topic":"delivery","given":{"是本人":true,"已过":29},"measured":{"可以开柜":true}}]
```

- 单专题可省略 `topic`。多专题时必须是清单里的入口名。`given` 给齐输入、当前状态和指定口径。`measured` 可以只包含这次真正测得的字段，`batch` 允许完全省略。整数用整值，判断用布尔值或“是”“否”，枚举用标签。明确不适用时用“不适用”。缺数据请省略字段，不能用零代替。
- 旧日志中的 `calculated` 和 `rules` 不参与判定，脚本会重新计算。输出的 `calculated` 是规格推导值，`measured` 只含输入记录提供的读数，`unmeasured` 列出没有实测的字段。批量计算按输入去重，仍按原顺序逐条输出。遇到非法输入、未知字段或重复键会拒绝读取。规格未确定、实测不符分别记录，观测文件与规格保持分离。
- `coverage FILE` 只看例子。使用 `--observations` 时只看观测。默认统计各专题自己声明的结论和分支，加 `--imports` 包含引入的部分。单条能重现不说明前态可达。覆盖检查对状态题从初态遍历，超预算时明确标注未完成。未固定的待选或合规候选需分开处理。

## 退出码和范围

| 退出码 | 含义 |
| --- | --- |
| 0 | 命令运行完成。默认模式可能含反例。diff 报告变化也会正常退出 |
| 1 | 解析、文件、依赖、结构映射或求解失败，不得声称检查通过 |
| 2 | check、impact、regress、change、mutate、coverage、feasible、audit 使用 `--strict` 后有反例、待确认、未完成或没有已声明的关联。finite 超预算也会返回 2。命令参数填写错误时先看提示 |

`--strict` 是机器检查的退出策略。变异测试有未覆盖变化、只跑了部分计划、缺清单或有未决基准时不会返回严格通过。覆盖检查报告的是样本范围，不替代规则检查。批量命令的 `differences` 需要调用者自行读取。它不能批准需求、保证原意无误或验证游戏实现。带假设、待定、待选的专题可能依然适合讨论。给人看报告时标明具体原因。

## 项目内自检

安装依赖后在 Skill 根目录运行 `python -m unittest discover -s tests -t . -v`。样例中故意包含错误，测试要求相应命令能找到它们。无需游戏工程、网站、账号或模型服务。
