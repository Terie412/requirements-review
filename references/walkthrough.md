# 跟着一次穿盾提案做完整评审

这里用一个虚构项目说明一次评审最终该给人看什么。分析器读取的文件都在 [示例目录](../assets/examples) 中，命令从 Skill 根目录运行。

## 第一步，先看现行约定

现行项目允许普通盾挡住物理和法术伤害，还有一种叫“实盾”的特殊护盾，连真实伤害也能挡。新手教学要求学员用盾挡住一次真实伤害。两个团队共同引用 [shield.req](../assets/examples/shield.req)，无需互相复制规则。

```text
rule S1 [F1]
    when 伤害类型 != 真实
    then 允许吸收 = true
rule S2 [F2]
    when 伤害类型 == 真实
    then 允许吸收 = 护盾类型 == 实盾
```

游戏设计者先提出“真实伤害一律穿透护盾”。[第一稿](../assets/examples/conflict.req) 加上 S3，没明确废止旧特例。

```text
import shield
fact F3 "新需求说，真实伤害一律穿透护盾。"
rule S3 [F3]
    when 伤害类型 == 真实
    then 允许吸收 = false
```

运行 `python scripts/review.py check conflict`。两种盾乘三类伤害，六种情况中只有一种冲突。真实伤害遇到普通盾，S2 和 S3 都说不能挡。换成实盾，S2 要求能挡，S3 要求不能挡。

**应该问谁什么**　请负责战斗规则的游戏设计者明确“一律”是否包括实盾。若要保留特例，使用 [override.req](../assets/examples/override.req) 的明确覆盖关系。这里继续演示另一种决定。

## 第二步，把明确废除特例的决定放进候选版

[确认过的原话](../assets/examples/proposal.txt) 明确说要废止实盾的旧特例。提案变成 [pierce.req](../assets/examples/pierce.req)。

```text
spec "如果取消实盾对真实伤害的例外"
import shield
intent "这个提案只写护盾变化。请用当前规格库查出所有需要复核的地方。"
fact F3 "真实伤害一律穿透护盾。"
remove W1 [F3] S2
rule S3 [F3]
    when 伤害类型 == 真实
    then 允许吸收 = false
```

独立复核时可以先导出一份只带原话和必要定义的材料。

```bash
python scripts/review.py pack pierce --source assets/examples/proposal.txt --out proposal-review.txt
```

收件人按包内读法判断原意和提案是否匹配。包里不含检查器答案。这里尚未引入教学模块，不能凭这份材料宣称其他系统都不受影响。

## 第三步，沿现行目录找回提案没提到的系统

```bash
python scripts/review.py impact pierce
```

[现行清单](../assets/examples/current.list) 的六项需求有两项引用护盾。受击结算逐层引入免死、扣盾和护盾判定。新手练习直接引入护盾。四个未连上的入口只表示未声明共享引用。若原意提到其他系统，仍需查它们是否用了不同名字描述同一个概念。

## 第四步，用同一次受击比较两版

用 [after_hit.req](../assets/examples/after_hit.req) 代表 V1，[change.req](../assets/examples/change.req) 代表加入提案后的 V2。两份规格都包含完整的受击流程。

```bash
python scripts/review.py diff after_hit change
python scripts/review.py ask after_hit 伤害类型=真实 护盾类型=实盾 伤害值=80 现有盾值=50 当前生命=60 有免死保护=是
python scripts/review.py ask change 伤害类型=真实 护盾类型=实盾 伤害值=80 现有盾值=50 当前生命=60 有免死保护=是
```

| 观察项 | V1 | V2 |
| --- | ---: | ---: |
| 允许吸收 | 是 | 否 |
| 实际吸收 | 50 | 0 |
| 剩余盾值 | 0 | 50 |
| 到达生命的伤害 | 30 | 80 |
| 触发免死 | 否 | 是 |
| 受击后生命 | 30 | 1 |
| 倒下 | 否 | 否 |
| 有回复资格 | 是 | 是 |
| 统计伤害 | 80 | 80 |

换成没有免死保护，V2 的人会倒下并失去回复资格。全部九项里有八项能找出变化的输入，可能是不同的输入。统计伤害在共同范围内保持不变，因为它记录“吸收量加到达生命的伤害”，两版总量相同。有依赖不代表结果必然会变。

## 第五步，找出哪一项历史承诺失效了

```bash
python scripts/review.py regress after_hit change
python scripts/review.py check full_review
```

第一条把受击结算的旧例子与保证拿到候选版重新检查。第二条使用 [组合专题](../assets/examples/full_review.req)，连同 [教学任务](../assets/examples/lesson.req) 一起核对。

```text
rule L3 [L1]
    练习完成 = 伤害类型 == 真实 && 允许吸收
exists L4 [L2] 练习完成
```

如果没有 L4，人人都无法完成练习依然符合 L3。L4 把“至少有一种办法能完成”变成了一条可核对的设计承诺。

## 交给决策者的报告示例

> **建议先处理教学目标，再合并。** 已确认实盾不再挡真实伤害。这项改动让新手练习没有任何通关办法。
>
> - **已明确的改变**　旧例 E2 要求实盾可吸收真实伤害。它与已确认的提案相反。入库时需一起更新旧例。
> - **请负责战斗规则的游戏设计者确认**　按原例 E3，60 点生命、50 点实盾、有免死保护时受到 80 点真实伤害，原本可剩 30 点生命。新提案让玩家用掉免死，只剩 1 点。这个结果也要保留吗？
> - **请负责新手教学的游戏设计者确认**　L3 要求挡住真实伤害，L4 要求至少有一种过关办法。取消实盾例外后，是否把练习改为抵挡物理伤害，或者更换教学目标？
> - **范围**　只评审了引用关系和有限规格。没有运行战斗代码，也没有核对目录之外的活动任务。

“改为抵挡物理伤害”只是备选方案。须等用户决定。若有授权再调整当前生效的定义、原始例子与教学要求，复验并保留这一版的变更理由。

## 非战斗场景也能这样用

运行 `python scripts/review.py check fees_v2`，新版单独看没有反例。运行 `python scripts/review.py regress fees fees_v2`，旧例 T1 在新版文件中已删除，仍能发现标价 100 时实收 95 变成 96。评审要问降费是否有意，以及用户界面和已有承诺是否一起更新。

若要练习独立转写复核，可把 [领奖草稿](../assets/examples/reward_draft.txt) 与 [候选转写](../assets/examples/reward_translation.req) 交给一个没看过本文的复核者，只提供下面命令生成的包，完成后再对照 [修正后示例](../assets/examples/reward.req)。

```bash
python scripts/review.py pack reward_translation --source assets/examples/reward_draft.txt --out reward-review.txt
```
