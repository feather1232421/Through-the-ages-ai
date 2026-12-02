# 铜矿专项 BC 后的 PPO 恢复试验

Set `TTA_REPO` to the source directory and `TTA_DATA` to the checkpoint/report directory before running the commands below.
300 种子 BC 从 `income_v3` 加铜奖励 950 轮权重出发，把首个 I 时代回合建铜提升到留出开局 115/120；但在独立 32 种子、64 场换边完整对战中，对 750 为 19／44／1，对 950 为 15／49／0，平均文化分落后约 38～40 分。完整结果见 [BC 记录](opening-bronze-bc-2026-11-21.md)。本试验检验完整对局 PPO 能否在保留有价值的早期建铜行为时，恢复其他发展和终局棋力。

两支都从同一个 BC checkpoint **只加载模型权重**，重新建立 Adam 优化器，从 PPO 第 0 轮开始。第 0 轮权重与 BC 完全相同；重建优化器不会立刻改变策略，后续 PPO 更新可能波动。BC 的优化器动量对应模仿目标，不应直接用于 PPO。两支均用 `income_v3` 的实际收入、农矿科技抓研奖励和终局奖励，`gae_lambda=0.95`；差别仅在是否额外给首回合建铜一次 `+0.02`。普通支可让 PPO 自行保留或放弃建铜，加铜支测试立即奖励能否帮助保留这一动作。两支使用相同训练种子、每轮 4 局、4 个收集进程、batch 32、1 epoch、学习率 `3e-5`；首阶段各 500 轮，每 50 轮保存一次，跳过 Random 评估。两支合计训练 1000 轮；输出目录互不覆盖，顺序运行避免双模型同时占满 GPU。

远端已放置可传参脚本 `${TTA_REPO}/run_bronze_bc_ppo_remote.sh`。在用户自己的 tmux 中运行：

```bash
bash "$TTA_REPO/run_bronze_bc_ppo_remote.sh" --branch both --iterations 500 --checkpoint-every 50 --collection-workers 4
```

`--branch plain|bronze|both` 选择分支；`--iterations` 是**每支**从 BC 初始化后累计的 PPO 轮数，日后可用相同命令提高目标到 1000 继续；`--train-seed` 可在首次启动前修改，续训时须保持不变。输出分别为 `${TTA_DATA}/income-v3-bc-ppo-plain-from950/` 和 `${TTA_DATA}/income-v3-bc-ppo-bronze-from950/`。脚本只写这两个新目录，不改 BC、750、950 的 checkpoint。训练尚未启动。

评估先比较第 50／100／250／500 轮的首回合建铜率，再让候选与 BC、950 用训练外新种子换边完整对战，检查文化分、胜率、文化建筑工人和后期矿产。若普通支迅速失去建铜而棋力恢复、加铜支保留建铜但仍落后，可继续研究低权重奖励或只约束开局策略；不能只按训练回报选模型。
