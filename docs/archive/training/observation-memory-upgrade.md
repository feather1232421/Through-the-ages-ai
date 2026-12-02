# 事件记忆与战略观察补全

## 本次范围

新增进入模型的观察：

- `private/own_prepared_events`：自己投放的事件记忆。
- `public/final_turns_remaining`：终局流程触发后，引擎确定的剩余全局回合数；触发前为 `None`，不是预测整局长度。
- `public/nobel_prize_established`：诺贝尔奖是否已经设立。
- `players/players/*/status/technologies_developed_this_turn`：本回合研发次数，用于理解诺贝尔奖条件。

待结算战争原本已进入 `public/pending_wars`，包含战争牌面、宣战方、目标、费用及幸福度惩罚；双方军力也已编码。本次增加实际宣战到结算的回归测试，没有将军事表现差直接归因于模型不知道自己宣战。

## 事件记忆的含义

引擎的 `observation(viewer_id)["own_prepared_events"]` 仅返回该座位自己的信息；旁观者返回空列表。

每条包含 `card`、`pile`、`count`、`revealed_count`：

- `pile="future"`：自己放入未来事件堆的该种牌面数量；`revealed_count=0`。
- `pile="current"`：上次未来事件堆转为当前事件堆时，自己贡献的该种牌面数量；`revealed_count` 是此后公开揭示的同种牌面数量。
- 当前堆耗尽并再次换堆后，旧批次的记忆退休。

**`count` 不是引擎透视得到的“自己的牌还剩几张”。** 遇到同名同年代副本时，不能根据公开揭示确定揭开的是谁的副本，所以保留贡献数量和公开揭示数量，让输入反映玩家实际知道的信息。列表按牌面排序，不带实例 ID，不透露洗牌顺序，也不透露对手投放牌面。

记忆由正常投放、换堆流程维护，旧 JSONL 重放会重建，无需修改存档格式。

## 旧 checkpoint 与迁移

旧 checkpoint 继续使用它保存的词表。张量化只对明确登记的新增字段做兼容过滤；其他未知字段仍报错。旧模型不会因更新引擎而突然接收新 token。

要使用新信息，需要显式迁移到一个新文件：

```powershell
# 在仓库根目录执行，TTA_PYTHON 指向已安装 PyTorch 的训练解释器。
$python = $env:TTA_PYTHON
$env:PYTHONPATH = (Resolve-Path src).Path
& $python -m scripts.archive.upgrade_lite_observation `
  --source runs/experiments/income-destroy-penalty-4m-32games-2026-11-08/checkpoint-iteration-512.pt `
  --output runs/experiments/observation-memory-2026-11-14/init.pt
```

迁移保留原有网络参数，并按字段名称复制旧状态 embedding；新增 10 个状态字段的 embedding 使用正常初始化。Adam 状态重置，来源路径记录到 checkpoint。新文件已存在时拒绝覆盖。

**复用权重不等于迁移后策略行为完全一致。** 新 token 会参与注意力，因此迁移后的模型需要续训和评估，不应直接替换在线模型。宽度 256 时增加 2,560 个参数，405 万参数模型变为 4,055,298 参数。

## 小规模试验

先验证迁移、推理和一次短训练，再进行棋力比较。下面的 8 轮仅是功能试跑，不足以证明棋力提升：

```powershell
& $python -m scripts.train_lite `
  --init-checkpoint runs/experiments/observation-memory-2026-11-14/init.pt `
  --checkpoint runs/experiments/observation-memory-2026-11-14/train/checkpoint.pt `
  --report runs/experiments/observation-memory-2026-11-14/train/report.json `
  --iterations 8 --games-per-iteration 4 --train-seed 7204000 `
  --eval-seeds 7900000 7900001 --model-seed 17 `
  --width 256 --heads 4 --layers 4 --numeric-mode signed_log1p_v1 `
  --reward-mode income_v1 --income-scale .001 --gae-lambda .95 `
  --early-destroy-penalty .03 --destroy-penalty-actions 60 `
  --batch-size 32 --epochs 1 --learning-rate .0001 `
  --device cuda --no-random-eval --checkpoint-every 8
```

正式比较需要从原第 512 轮 checkpoint 同时开启未迁移的对照分支，使用相同训练种子、预算和超参数，两个分支都重置优化器。新信息分支不要只与未续训的旧模型比较，否则无法分离继续训练的收益。

`evaluate_lite.py` 已允许不同观察词表的模型对战：双方各自使用 checkpoint 内的张量器。评估报告同时保存双方 numeric mode。按相同游戏种子轮换座位，测试集与训练集分离。

## 本次已完成的验证（2026-11-14）

- 引擎、编码、事件、战争、时代和重放相关测试：78 项通过，另有 2 项子测试通过。
- 张量化、模型、PPO、旧词表兼容、迁移及不同词表评估路由测试：47 项通过。
- 第 512 轮权重已迁移至 [init.pt](../../../runs/experiments/observation-memory-2026-11-14/init.pt)，未覆盖源 checkpoint。
- 使用真实迁移权重在 CUDA 上执行了 1 轮、1 局功能试跑：269 个决策，9 次 minibatch 更新；采样约 15.94 秒，更新约 13.43 秒。
- [试跑报告](../../../runs/experiments/observation-memory-2026-11-14/smoke/report.json)及[试跑权重](../../../runs/experiments/observation-memory-2026-11-14/smoke/checkpoint-iteration-1.pt)单独保存。

试跑只确认流程可运行，没有执行正式续训或棋力评估。后续对照实验从 `init.pt` 开始，避免把单局试跑混入实验预算。

## 相关实现与测试

- [引擎事件记忆](../../../src/tta/engine/game.py)
- [玩家与公共、私有状态编码](../../../src/tta/ai/encoding.py)
- [字段 schema](../../../src/tta/ai/state_schema.py)
- [旧词表兼容](../../../src/tta/ai/tensorization.py)
- [checkpoint 迁移](../../../scripts/archive/upgrade_lite_observation.py)
- [隐私、重放、终局和战争观察测试](../../../tests/test_ai_observation_memory.py)
- [权重复用、旧输入兼容和模型梯度测试](../../../tests/test_ai_observation_migration.py)
