# 两回合铜矿—哲学开局 BC

`scripts.train_opening_bronze_philosophy_bc` 从已有 checkpoint 采集短开局，只给两个原子动作贴模仿标签：首个 I 时代内政回合合法建铜时选择 `Build("bronze")`；下一个 I 时代内政回合、已建铜且合法建哲时选择 `Build("philosophy")`。A 时代选牌回合不计入。普通拿牌、结束回合、增加人口等都没有 BC 标签。

采集时把增加人口放在三种位置生成不同局面：四分之一座位在首回合建铜前，四分之一在首回合建铜后，其余一半在次回合建哲前。第一回合已有空闲工人；若次回合没有空闲工人，采集器会额外执行一次合法的增加人口动作来抵达建哲局面，但不会训练这个人口动作。其它动作仍由来源模型采样。若因为它们消耗矿石或占满城市建筑名额，下一回合仍没有合法建哲，报告会记入 `bronze_without_legal_followup`，该局面不会伪造哲学标签。

BC 训练在两个目标上使用等权损失，并用来源模型的策略 KL 约束其他动作分布。训练期间的定向动作只用于构造样本；保存的模型不含强制动作。报告中的 `collection` 是有引导采集，`holdout_unbiased_before/after` 是独立种子的无引导短开局，两者不能混看。训练后的重点是无引导的 `first_turn_bronze` 和 `second_turn_philosophy_after_bronze` 是否都上升；之后还要用独立完整对局评估棋力和粮矿科技链条。BC checkpoint 的优化器是新建的；若再接 PPO，仍需按新的 reward 配置初始化 PPO 优化器。

```bash
PYTHONPATH=src:. python -m scripts.train_opening_bronze_philosophy_bc \
  --source <source.pt> --output <new-run/model.pt> \
  --report <new-run/report.json> \
  --seed-start <unused-seed-start> --seed-count 300 --device cuda
```

不要与 `income_v5` 的开局铜 `0.05` 奖励混为一项：BC 先解决两步动作很少被采样的问题；PPO 奖励是否能维持习得行为，需要另做训练和评估。当前只准备了训练入口，没有启动正式 300 种子 BC 或 PPO。
