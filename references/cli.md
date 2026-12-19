# 在用户工程中运行检查器

入口是此 Skill 目录下的 [scripts/review.py](../scripts/review.py)。示例以 Skill 根目录为当前目录。在实际项目中用脚本和规格的完整路径，尤其是目录里有空格时。不要把技能目录当成用户项目，也不要把业务规则写进工具脚本。

## 运行环境

使用 Python 3.11 或更新版本。标准库支持 `list`、`validate`、`ask`、`finite`、`pack`。完整分析需要 Z3、Hypothesis 和 sortedcontainers。优先使用已有 Python 环境。缺包时如允许安装，从 Skill 根目录执行以下命令即可将依赖限制在本地。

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
| `ask FILE 字段=值 ...` | 一组具体输入的结果和命中条款。要给全输入、当前状态、待选口径或候选值。它本身不证明这组状态可达 |
| `finite FILE` | 标准库逐个枚举单步输入，最多 60000 组。只检查单步问题，不验证所有路径、影响关系或候选集合 |
| `pack FILE [--source 草稿路径] [--out 新文件.txt]` | 展开文件与通用读法。加原话时以 JSON 字符串保存供复核，机器求解只读正式条款。默认输出到终端，写文件时拒绝覆盖。再次打包请重新提供原始草稿 |
| `check FILE` | SMT、可行解释和适用的关系检查，小题另做枚举核对。涉及状态时走可达图及有界路径。普通专题还会做边界或性质抽样 |
| `impact PROPOSAL --index 清单路径` | 按共享模块找到使用者，在内存里合并并比较检查结果。显示新增问题和引用路径。不自动合并没有共享定义的专题 |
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
- `check`、`impact`、`diff`、`regress` 支持 `--json`。检查完整性时关注 `status`、`issues`、`questions`、`assumptions`、`readings`、`temporal`、`effects`。有状态时 `smt.issues` 可能包含从起点走不到的状态，先查看 `temporal.failures` 和有界路径。

## 退出码和范围

| 退出码 | 含义 |
| --- | --- |
| 0 | 命令运行完成。默认模式可能含反例。diff 报告变化也会正常退出 |
| 1 | 解析、文件、依赖、结构映射或求解失败，不得声称检查通过 |
| 2 | check、impact、regress 使用 `--strict` 后有反例、待确认、未完成或没有已声明的关联。finite 超预算也会返回 2。命令参数填写错误时先看提示 |

`--strict` 是机器检查的退出策略。它不能批准需求、保证原意无误或验证游戏实现。带假设、待定、待选的专题可能依然适合讨论。给人看报告时标明具体原因。

## 项目内自检

安装依赖后在 Skill 根目录运行 `python -m unittest discover -s tests -t . -v`。样例中故意包含错误，测试要求相应命令能找到它们。无需游戏工程、网站、账号或模型服务。
