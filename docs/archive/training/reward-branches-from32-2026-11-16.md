# 第 32 轮起点的奖励分支对照

日期：2026-11-16。用户选择从补全观察模型第 32 轮检查点出发，每支再训练 64 轮，到总第 96 轮。原 `income_v1` 分支已经按此路线完成，作为保留奖励的对照。军力／内政细化奖励的定义尚未确定，不擅自启动该分支。

## 已明确的纯终局分支

- 起点：`runs/experiments/observation-memory-2026-11-14/compare-32/augmented/checkpoint-iteration-32.pt`。
- 保留模型权重、Adam 状态、CPU/CUDA 随机状态、训练种子 `7205000` 起和第 32 轮之前的训练历史。分支文件在 `runs/experiments/reward-branches-from32-2026-11-16/terminal-gae/`，不覆盖原分支。
- 从第 33 轮起仅给终局胜负奖励；不再给普通回合收入奖励或前 60 步拆除惩罚。仍使用 γ=1、按本人决策 λ=0.95 的 GAE。原代码 `terminal` 模式默认使用 Monte Carlo；本次新增 `--terminal-gae`，避免比较时把奖励和优势估计器一起改变。
- 两支配置除奖励外保持一致：每轮 4 局、batch 32、1 epoch、学习率 0.0001、CUDA、每 8 轮保存、跳过 Random 评估。第 33–96 轮使用与原分支相同的种子。

分叉前已确认第 32 轮模型、优化器各状态缓冲区、CPU/CUDA RNG 与原检查点逐项一致；用 `--resume --iterations 32` 验证了配置可恢复且没有额外训练。`tests/test_ai_lite_train.py` 和 `tests/test_ai_income_rewards.py` 共 27 项通过。第 33–96 轮已完成，存档包含第 40、48、56、64、72、80、88、96 轮，训练进程正常退出。

## 留出对战与行为

纯终局第 96 轮对保留原奖励第 96 轮：新种子 `7908000–7908063`，每种子轮换两个座位，128 局中 **76 胜、51 负、1 平**。按种子配对的得分率为 **59.77%**，20,000 次 bootstrap 的 95% 区间为 **51.56%–68.36%**。这批对局支持纯终局分支优于保留奖励分支，但区间靠近 50%，仍宜在新种子上复验。完整对战报告见 `runs/experiments/reward-branches-from32-2026-11-16/terminal-gae-vs-income96-64-seeds.json`；自动重放行为矩阵见 `docs/archive/training/reward-branches-from32-analysis-2026-11-16.md`。

自动分析中，纯终局分支的终局文化分均值为 194.95，对照为 174.65。纯终局分支宣战 26 次，对照 69 次；完成持续产文化奇观 164 座，对照 100 座；高产文化建筑增员 308 人，对照 224 人。两支仍有不同的开局建铜倾向，纯终局分支前 40 个全局动作内新增铜矿工人的对局为 2/128，对照为 30/128。以上为行为相关性，不单独证明哪个动作造成胜率差异。

`scripts/battle_agents.py` 是可循环调用的通用对战入口。`--agent` 按身份顺序重复 2–4 次，接受检查点路径或 `random`；`--seed` 可重复指定离散种子，或用 `--seed-start` 与 `--seed-count` 指定连续区间。每种子循环轮换所有座位，输出逐局文化分、胜者、动作数、回放以及按 agent 汇总。例如：

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
python -m scripts.battle_agents `
  --agent runs/experiments/reward-branches-from32-2026-11-16/terminal-gae/checkpoint-iteration-96.pt `
  --agent runs/experiments/observation-memory-2026-11-14/compare-32/augmented/checkpoint-iteration-96.pt `
  --seed-start 7909000 --seed-count 64 `
  --output runs/experiments/reward-branches-from32-2026-11-16/next-battle.json
```

## 待确定的第三支

用户提出更细的军力和内政奖励，但尚未决定奖励口径与系数。实现和训练前应先明确：奖励是可在终局归零的状态势差，还是直接增加军力／内政增长的回报；如何度量军事准备、威胁与内政可兑现收益；各分量相对终局胜负 ±0.5 的尺度。该分支同样应从第 32 轮的完整检查点状态出发，使用相同训练预算和独立评估种子。

## 后续实验（2026-11-17）

另从同一第 32 轮起点训练终局奖励、GAE λ=0.99 的分支至第 96 轮。与上述 λ=0.95／96 在新种子 `7910000–7910063` 轮换座位对战，λ=0.99 获 **47 胜、80 负、1 平**。报告在 `runs/experiments/reward-branches-from32-2026-11-16/lambda099-vs-095-clean-64-seeds.json`。增大 λ 没有改善这批对战结果；行为上科技较好、文化较差，不能仅凭一项指标推断整体更强。

又把 λ=0.95／96 继续训练 32 轮到第 128 轮，使用完整检查点恢复权重、优化器和随机状态。用 `7920000–7920063` 的 64 个新种子轮换座位对固定的第 96 轮，对战 **24 胜、103 负、1 平**；报告在 `runs/experiments/reward-branches-from32-2026-11-16/terminal095-128-vs-96-64-seeds.json`。恢复的优化器步数从 3468 继续到 4560，因此目前没有证据表明退步由未恢复优化器或加载错权重造成。继续训练在这批对战中明显退步，不宜把“轮数更多”当成默认提升。上述 `runs/` 产物保存在本机，未纳入 Git。

用户的人机对局 `tta/tta-69120.jsonl` 中，第 96 轮纯终局模型表现出有威胁的前中期军力与文化，但后期经济断档；这是一局定性观察，不当作胜率证据。下一步可比较新定义的收入奖励 `income_v2`，其权重、实现状态和速度检查见 `docs/archive/training/income-v2-weights-and-performance-2026-11-17.md`。该奖励目前仅实现与测试，尚未训练。
