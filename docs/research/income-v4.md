# income_v4 奖励试验

全套奖励项目与实际第 2000 轮配置见 [Lite PPO 奖励总览](reward-overview.md)。

`income_v4` 完整继承 `income_v3` 的终局胜负、每回合实际粮矿科技收入、首次抓取／研发农矿科技奖励。开局建铜奖励仍可用 `--opening-bronze-bonus` 单独启用，默认关闭。新增项目只作用于当前动作的玩家，训练报告分别记录次数和总额：

| 触发 | 默认奖励 | 参数 |
| --- | ---: | --- |
| 结束民政回合时每剩 1 个白点 | −0.001 | `--unused-civil-penalty` |
| 结束回合时每 1 单位应付腐败 | −0.001 | `--corruption-penalty-scale` |
| 结束回合时面临起义 | −0.02 | `--uprising-penalty` |
| 主动更换政体，每新增 1 个基础白点 | +0.005 | `--government-civil-bonus` |
| 主动增加人口，每执行 1 次动作 | +0.002 | `--population-bonus` |

起义回合不进行正常腐败结算，因此此时只计起义与剩余白点惩罚。政体奖励仅针对 `ChangeGovernment` 或用行动牌更换政体后**实际增加**的基础白点；原地换政体不奖励。增加人口包括普通动作和人口行动牌，事件白送人口不奖励。农矿上工人仍没有单独奖励，后续实际收入沿用 v3 口径。默认数值是试验起点，需与 v3 进行同种子换座 battle 和长审核，不能仅凭训练 reward 总和判断棋力。

事件没有单独的即时 reward。准备事件时揭示并结算的收益或损失，会通过改变未来收入、局面和终局胜负间接反馈；如果事件直接给资源或科技，它不会被“普通回合实际收入”计为该次事件的收入。GAE 按每个座位自己的决策序列回传，不会把一名玩家的奖励当成另一名玩家的奖励。将来若增加事件 reward，应按**实际受益／受损玩家**记录，而不是简单给准备事件的人。

例如在现有权重上开新试验时，用新的 checkpoint 和报告路径，并明确 `--reward-mode income_v4`：

```bash
python -m scripts.train_lite --reward-mode income_v4 \
  --init-checkpoint <source.pt> --checkpoint <new-run/checkpoint.pt> \
  --report <new-run/report.json> \
  --unused-civil-penalty 0.001 --corruption-penalty-scale 0.001 \
  --uprising-penalty 0.02 --government-civil-bonus 0.005 \
  --population-bonus 0.002
```
