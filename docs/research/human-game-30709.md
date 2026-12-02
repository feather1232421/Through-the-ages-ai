# 30709 内政对局示范

真人执第二座，对手为 peace-sota。原局比分为真人 328∶211。按建筑学新费用复盘后，第一座基础宗教付 3 矿，省去丘吉尔上任后的一座基础宗教，其余决策按原顺序重放，终局为 326∶211。诺贝尔在 III 代结束时自然离场，双方的诺贝尔奖得分均为 0。

训练使用修正版。全局共 326 个动作，其中真人操作 177 次，168 次有至少两个合法选项。同类别也可能构成决策，例如从牌列的两张不同牌中选择一张。按 A／I／II／III／IV 时代分别有 2／40／59／48／19 条。原局与修正版属于同一父局，训练与验证按整局划分。

在仓库根目录运行以下命令，可从本地回放重建示范集。输出目录应为新目录。

```sh
python -m scripts.extract_human_replay --replay tta/tta-30709-re.jsonl --dataset runs/data/datasets/human-30709-re --seed 30709 --all-choices
```

`positions.jsonl` 索引每步选招前的局面，`labels.jsonl` 记录真人实际选择的合法动作，`human-replay-selection.json` 记录来源和筛选统计。BC 读取入口为 `tta.ai.curation.labeled_decisions`。
