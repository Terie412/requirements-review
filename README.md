# requirements-review · 需求评审

策划说“真实伤害以后穿透所有护盾”。战斗组知道要调整特殊护盾，可谁会提醒他们，新手教学最后一步恰好要求玩家用盾挡住真实伤害？

这个 Codex Skill 把自然语言需求整理成能检查的中文 `.req` 规格。它帮团队在写代码前发现冲突、遗漏和意外变化，给出能复现问题的输入、操作过程和需要人决定的取舍。检查器只读规格和显式提供的能力资料、样本，与游戏引擎、战斗框架和业务代码无关。

**[Skill 入口](SKILL.md) · [完整评审案例](references/walkthrough.md) · [DSL 语法](references/dsl.md) · [分析方法](references/methods.md) · [技术可行性](references/feasibility.md) · [多终端](references/targets.md) · [命令手册](references/cli.md)**

## 从一句话到下一版需求

```mermaid
flowchart TD
    A["策划用自然语言描述改动"] --> B["AI 转写成候选条款"]
    B --> C["AI 独立对照原话与条款"]
    C --> D["在副本中合并为 V2"]
    V["现行规格库 V1"] --> D
    D --> E["自洽性检查<br/>哪些情况会出错？"]
    D --> F["规格差异分析<br/>谁的行为会改变？"]
    D --> G["回归验证<br/>哪项旧承诺会失效？"]
    D --> I["技术可行性<br/>每个必选环境都能兑现吗？"]
    E --> H["汇总反例，由负责人裁决"]
    I --> H
    F --> H
    G --> H
    H -->|需澄清| B
    H -->|批准后更新| V
```

团队只维护一份现行需求。原始草稿用于转写和复核，获准后把规则、边界、设计意图和验收场景放在一起。人在评审时只需看具体后果，历史修改及理由由版本控制保存。[各步骤怎么操作](references/workflow.md)

## 看一份实际的 DSL

以 [welcome.req](assets/examples/welcome.req) 为例，设计者想让没有领到奖励的人还能重试。

```text
专题 发放失败后还能重试吗
范围 一名有资格的用户，当天尚未成功领取。
意图 不让一次失败用掉当天的机会。
依据 F1 本次发放成功后才算领过，发放失败可重试。
输入 发放成功 : 判断
结论 允许重试 : 判断
规则 R1 据 F1 当 总是 则 允许重试 = 非 发放成功
例子 E1 给 发放成功=否 应 允许重试=是
例子 E2 给 发放成功=是 应 允许重试=否
```

## 如何使用

仓库根目录就是技能目录。可以直接向 Codex 提供 [SKILL.md](SKILL.md) 路径，或把仓库放入 Codex 的个人 skills 目录，目录名保持为 `requirements-review`。在能发现该技能的对话中试试下面的请求。

> 用 $requirements-review 评审这份新需求。先核对是否忠实于原话，再结合现行规格找冲突和遗漏。请用具体场景解释影响，先不要改动已批准的规则。

复核原文和制作审查包无需游戏工程。自带的命令行检查器使用 Python 3.11 及以上。下列命令从仓库根目录运行。

```bash
python scripts/review.py validate welcome
python scripts/review.py finite conflict
```

如需精确求解、历史路径或性质测试，先将依赖装在仓库的私有目录中。

```bash
python -m pip install --target .deps -r scripts/requirements.txt
python scripts/review.py check conflict
python scripts/review.py impact pierce
python scripts/review.py diff after_hit change
python scripts/review.py regress after_hit change
```

| 命令中的示例 | 应当看到什么 |
| --- | --- |
| `check conflict` | 六种组合中，真实伤害遇到实盾时，两条要求给出相反答案 |
| `impact pierce` | 直接取消例外后，受击结算改变，新手教学 L4 再也无法完成 |
| `diff after_hit change` | 九项结果里有八项能举出变化的输入，统计伤害保持不变 |
| `regress after_hit change` | 旧例 E2、E3 不再满足。有免死保护就不会倒下的保证依然成立 |

带文件扩展名的参数指向自己的项目，例如 `python scripts/review.py check specs/claim.req`。不带扩展名的短名调用 [内置示例](assets/examples)。示例故意包含反例、待定项和正确对照。

## 这条需求写清楚了，每台设备都能做到吗？

玩家第二次被击中，只受控 187.5 毫秒。按 25 毫秒一步结算，最早能在 200 毫秒恢复操作。提高到每秒 80 步解决了时间问题，但如果每步都存快照，模拟中的三秒历史会从 154,880 字节涨到 308,480 字节，超过 192 KiB 的上限。

同一份[需求](assets/feasibility/window.req)可以分别对照[两种结算方案](assets/feasibility/budget.toml)和[多端支持清单](assets/feasibility/window.toml)。第一条命令会指出两条路径各自失败的原因。第二条展示独显、集显如何分别走获准路径，以及缺少样本的可选设备。第三条把按微秒定义的边界和每 25 毫秒一次的采样结果分开。全部使用虚构配置和样本。

```bash
python scripts/review.py feasible assets/feasibility/window.req --profile assets/feasibility/budget.toml
python scripts/review.py feasible assets/feasibility/window.req --profile assets/feasibility/window.toml --catalog assets/feasibility/devices.toml
python scripts/review.py coverage assets/feasibility/window.req --observations assets/feasibility/timing.json --grid 已过=25000
```

想检查“单击马上出招，双击又不能触发第一招”、连续请求与整数均分，见[决策与时限](references/feasibility.md)。项目能力、探测结果和测量批次的填写方法见[终端与预算](references/targets.md)。

## 条款都自洽，改错一个等号能发现吗？

收件人的取件码在第 30 分钟仍然有效。仅测试第 29 和 31 分钟，就算把“含 30”误改成“不含 30”，原有例子依然成立。另一组负责手工核验的人却写过第 30 分钟的承诺。

```bash
python scripts/review.py audit delivery --source assets/examples/delivery_source.txt --review assets/examples/delivery_review.json
python scripts/review.py coverage delivery --observations assets/examples/delivery_observations.json
python scripts/review.py mutate delivery --kind boundary
python scripts/review.py mutate delivery --kind boundary --index assets/examples/review_lab.list
python scripts/review.py change fees fees_v2
```

第一条用手写示例复核记录演示怎样找出没写进规格的整项要求。第二条会给出正好第 30 分钟这个缺失样本。后面两次试改只在内存做，带上对应清单后，人工核验的 P3 能拦住这个错误。最后一条还会追查新版删掉的旧例子。详见[逐步复验与结果解释](references/review-quality.md)。

## 工具能判断什么

- **AI 交叉审查**用原话查错写、漏写和擅自补全。只有独立上下文真的完成了复核，才能标为独立审查。脚本不会自行上传原文。
- **静态检查、枚举和 SMT/Z3** 用于结构、条件覆盖、冲突、数值边界与反例求解。
- **模型检查与性质测试** 用于可达状态、操作顺序、无限等待和失败序列。抽样未发现错误不等于证明没有错误。
- **差异分析和回归验证** 区分有意的变化和被破坏的旧承诺。检查结果不能自动批准入库。
- **技术可行性** 把规格与明确给出的架构、平台、设备和样本对照。每次区分硬性矛盾、特定条件下的限制和缺少证据。
- **变异测试** 试改边界、时长、次数、系数、分档与逻辑，找出行为变化但没有约束报警的场景。是否有错由原意和已批准的决定判断。
- **覆盖分析** 分开统计字段、判断两面、条件、边界、分档与状态迁移。没有观测日志时只讨论规格里的例子。

原文和规格同时遗漏的信息仍可能无法发现。模型的结论只适用于声明的范围。详见 [一次独立复核找出的两处转写错误](references/cross-review.md)。
