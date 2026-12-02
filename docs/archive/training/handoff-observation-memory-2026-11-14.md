# 交接：事件记忆与观察补全

原始交接：2026-11-14；对照结果补充：2026-11-15；追加续训、第 64 轮检查点和奖励分支结果补充：2026-11-16。下文保留原始交接的历史过程，当前实验结论见[32 轮对照记录](observation-memory-compare-32-2026-11-15.md)、[追加 64 轮续训记录](observation-memory-continue-64-2026-11-16.md)与[奖励分支对照](reward-branches-from32-2026-11-16.md)。

## 先读这一段即可

用户希望提高 TTA AI 棋力，但不希望同时展开很多方向。观察补全、旧模型迁移和单局试跑已完成。**2026-11-15 又完成两支各 32 轮、128 局的等预算训练，以及 64 个留出种子、轮换座位的 128 场对战；补全观察模型 86 胜、40 负、2 平。**方法、权重和限制见[对照记录](observation-memory-compare-32-2026-11-15.md)。

2026-11-16 从补全观察第 32 轮继续到第 96 轮；对第 32 轮的 128 场留出对战为 **56 胜、71 负、1 平**，未见续训收益。另用 64 个新种子复核中间检查点：**96 对 64 为 68／59／1，64 对 32 为 63／64／1**，两组配对重采样区间均跨过 50%，第 64 轮未显示明确优劣。第 64 轮在对战中显著减少宣战与高产文化建筑工人，详见[评测矩阵](observation-memory-64-comparisons-2026-11-16.md)。下一步若要提高结论可信度，可用另一组训练种子复现，先不要重新展开整份审查、重构网络或引入对手池。当前没有后台训练需要接管。

同日从补全观察第 32 轮分叉，仅保留终局奖励、维持 GAE，续训到第 96 轮。与保留原奖励的第 96 轮在 64 个新种子、轮换座位的 128 局中 **76 胜、51 负、1 平**，配对得分率 59.8%（bootstrap 95% 区间 51.6%–68.4%）。见[奖励分支记录](reward-branches-from32-2026-11-16.md)。军力／内政细化奖励的第三支尚未定义，不应自行启动。

用户最后请求制作本交接文档；不是要求立即启动长训练。用户很在意额度和沟通成本，回答简洁，不反复要求确认已经授权的工作。

## 环境：已找到能用的解释器，不需要再安装

已有验证通过的 PyTorch conda 环境 `pytorch`。2026-11-15 已重新验证项目导入、PyTorch 和 CUDA。当前会话不一定激活该环境，运行前可按下方设置。

PyTorch `2.6.0+cu118`，CUDA 可用，GPU 为 **NVIDIA GeForce RTX 3060 Laptop GPU**。

从项目根目录执行：

```powershell
conda activate pytorch
$env:PYTHONPATH = (Resolve-Path src).Path
python -B -c "import torch, tta.ai; print(torch.__version__); print(torch.cuda.is_available())"
```

这些是当前 PowerShell 会话设置，不必改系统环境。

之前出现的六个测试收集 ERROR，都是此解释器找不到项目的 `tta.ai`，原因是没有加 `src`。加上源码路径后同一批测试 **47 项全部通过**，不是六处实现缺陷。

不要再次绕路：

- 仓库 `.venv` 和默认 Python 没有可用的 PyTorch。
- C 盘 Python 3.10 虽有 torch，但缺少依赖。
- 尝试下载安装时遇到超时、旧 pip 代理兼容及 SSL 连接错误；不是项目不能安装。
- `runs/experiments/observation-memory-test-env/` 是当时创建的未完成隔离环境，未用于最终验证，无需继续修复。

## 用户讨论中的两项纠正

1. **终局倒计时不是整局长度预测。** 牌堆耗尽前无法确定还剩多少回合。新增输入直接使用引擎 `final_turns_remaining`，终局流程触发前为 `None`，触发后为确定的全局剩余回合数。此前审查把这一项的潜在作用说得过大，已向用户纠正。
2. **模型原本知道自己宣战。** `public/pending_wars` 已有战争牌面、宣战方、目标、费用和幸福度惩罚，玩家军力也已编码。本次实际宣战到结算的回归测试通过，不能把军事弱归因为这一字段缺失。尚未确定军事弱的唯一原因。

真正确认的遗漏包括自己投放的事件记忆、终局触发后的剩余回合数、诺贝尔奖相关信息。

## 已实现的内容

| 文件 | 改动 |
| --- | --- |
| `src/tta/engine/game.py` | 新增本人事件记忆观察；换堆时保存自己的贡献快照及公开揭示起点；玩家观察增加本回合研发计数 |
| `src/tta/ai/encoding.py` | 编码本人事件记忆、终局回合数、诺贝尔奖状态及研发计数 |
| `src/tta/ai/state_schema.py` | 声明新增 10 个状态字段 |
| `src/tta/ai/tensorization.py` | 旧词表仅过滤明确登记的新字段，旧模型输入保持兼容；其他未知字段仍报错 |
| `src/tta/ai/lite_train.py` | 增加 `upgrade_observation_checkpoint`，抽取共享状态字段迁移逻辑；保留旧 civil selection 迁移入口 |
| `scripts/archive/upgrade_lite_observation.py` | 显式 checkpoint 迁移命令（历史入口） |
| `scripts/evaluate_lite.py` | 允许不同观察 schema 的模型对战，双方使用各自 tensorizer；报告记录对方 numeric mode |
| `tests/test_ai_observation_memory.py` | 隐私、重复牌、牌序、重放、终局、诺贝尔奖和战争观察回归 |
| `tests/test_ai_observation_migration.py` | 旧张量一致、权重复用、新输入、梯度、迁移覆盖保护和不同 schema 评估路由 |
| `tests/test_ai_lite_train.py` | 更新新增字段后的参数数量断言 |

### 事件记忆语义，后续不要误改成透视

原引擎已有 `event_placement_sources[instance_id] = player_id`。本次新增：

- `current_own_event_snapshot`：换堆时按玩家保存自己的贡献。
- `current_event_past_start`：本批当前事件对应的公开揭示记录起点。
- `_own_prepared_event_view(viewer_id)`：构造 `observation["own_prepared_events"]`。

模型字段为 `private/own_prepared_events`，每条包含：

```text
card: 牌面 ID、时代、种类
pile: current 或 future
count: 自己贡献的该种牌面数量
revealed_count: 本次换堆以来公开揭示的该种牌面数量
```

`future` 的 `revealed_count` 为 0。`current` 的 `count` 是换堆时贡献的数量，**不是当前隐藏堆中自己还剩多少张**。同名同年代牌被揭示时，不利用实例 ID 判断究竟是谁的副本。下一次换堆后旧批次退休。

只有本人能看到自己的记录；旁观者为空；列表按牌面排序，不暴露隐藏顺序，不带实例 ID，不泄漏对手投放牌面。旧 JSONL 正常重放可重建记忆，不需要修改存档格式。

## checkpoint 与训练产物

所有路径相对于仓库根目录：

| 用途 | 路径 |
| --- | --- |
| 原主线第 512 轮，保留未覆盖 | `runs/experiments/income-destroy-penalty-4m-32games-2026-11-08/checkpoint-iteration-512.pt` |
| 新观察迁移初始化，正式实验起点 | `runs/experiments/observation-memory-2026-11-14/init.pt` |
| 单局试跑报告 | `runs/experiments/observation-memory-2026-11-14/smoke/report.json` |
| 单局试跑权重 | `runs/experiments/observation-memory-2026-11-14/smoke/checkpoint-iteration-1.pt` |

迁移保留旧网络权重，并按字段名称复制状态 embedding；只初始化新增字段参数。Adam 重置。宽度 256 时新增 2,560 个参数，总参数由 **4,052,738** 变为 **4,055,298**；新词表共有 251 个 state fields。

**迁移保留旧权重，不保证迁移后行为完全不变**：新 token 会参与注意力。不能把迁移模型未经评估直接切成线上模型。

`init.pt` 已存在，不要重复运行同输出路径的迁移命令；脚本会拒绝覆盖。需要正式新实验时用 `--init-checkpoint` 开始新训练目录，不使用 `--resume` 去恢复一个没有匹配 report 的迁移文件。

## 已完成的验证

### 引擎和编码

使用仓库 `.venv`，以下测试共 **78 项通过，另有 2 项子测试通过**：

```text
tests/test_ai_observation_memory.py
tests/test_event_preparation.py
tests/test_ai_public_encoding.py
tests/test_wars.py
tests/test_age_transitions.py
tests/test_age_iii_civil_cards.py
tests/test_agents_and_match.py
```

### 模型、迁移与训练代码

使用 E 盘 PyTorch 解释器并添加 `src`，以下共 **47 项通过**：

```text
tests/test_ai_observation_migration.py
tests/test_ai_selection_migration.py
tests/test_ai_state_schema.py
tests/test_ai_tensorization.py
tests/test_ai_transformer.py
tests/test_ai_lite_train.py
```

合计 **125 项测试＋2 项子测试**。本轮没有运行全仓测试或前端构建，不要声称全套通过。若没有新改动，无需为了交接重复这些验证。

### 真实模型的单局训练试跑

从迁移的 `init.pt` 开始，在 CUDA 上完成 1 轮、1 局：

- seed `7204000`，269 个训练决策，9 次 minibatch 更新。
- 采样约 15.94 秒，更新约 13.43 秒。
- checkpoint 和报告已保存，详见上表。
- 没有执行 Random 或 checkpoint 棋力评估。

这只证明真实权重在新输入下能完整采样、反向更新和保存，不是棋力提升证据。正式对照从 `init.pt` 开始，不从这份单局试跑权重开始。

## 原交接建议：一次小范围、可归因的对照（现已执行）

先用简短说明与用户确定正式试验预算；不要把审查报告的全部建议重新抛给用户。

建议比较两个分支：

1. 对照：从原第 512 轮权重开启新训练，仍用旧词表。
2. 实验：从新 `init.pt` 开启新训练，使用补全观察。

两个分支都使用 `--init-checkpoint` 重置优化器，训练种子、局数和超参数相同。否则只把新分支与未续训的第 512 轮比较，会混入继续训练的收益。

原主线超参数：

```text
width=256, heads=4, layers=4
numeric_mode=signed_log1p_v1
reward_mode=income_v1, income_scale=.001, gae_lambda=.95
early_destroy_penalty=.03, destroy_penalty_actions=60
batch_size=32, epochs=1, learning_rate=.0001
games_per_iteration=4, device=cuda, random_eval=False
```

新分支 8 轮功能试跑命令已写在 [观察补全说明](observation-memory-upgrade.md)，**该 8 轮命令尚未执行**。正式棋力实验可采用更长但有限的等预算训练，再以相同留出种子轮换座位。已有旧主线训练到 seed `7202047`；本次单局用了 `7204000`。训练与评估种子分离，避免反复使用开发评估集当最终留出集。

当前只加了观察，没有改奖励、GAE、PPO 超参数、对手分布或网络结构。暂时保持这些因素不变。

## 原审查结论，仅供需要时查阅

- PPO mask、旧 log probability、按玩家 GAE 等主体实现未发现明显公式错误。
- λ=.95 按自身原子决策衰减，长期信用分配是合理嫌疑，不是已确诊错误。
- 当前 `terminal` 模式是 Monte Carlo，`income_v1` 使用 GAE；直接比较它们会同时改变奖励和估计器。
- 主线每轮 4 局、全当前自博弈；累计 512 轮、2048 局、560151 决策。
- 重放确认 512 对 448 为 35／29；512 主动战争 13 胜、23 负、4 平。
- 同批 64 场中，512 建兵 211 次、撤兵 56 次，其中 3 次下一次自身决策立即撤同类单位。不是所有撤兵都错误。
- 近期版本间提升证据有限，不能依靠 Random 饱和胜率或自博弈文化分判断棋力。

完整研究报告：[ai-research-review-2026-11-14.md](ai-research-review-2026-11-14.md)。其中记录的是修改前的审查状态；本交接和[观察补全说明](observation-memory-upgrade.md)记录后续落实情况。

## 工作区与授权边界

- 本次改动尚未提交 Git；保留所有未提交内容。
- `tta/` 是用户原有的未跟踪目录，含重放文件，**不要删除**。审查文档也是前一任务创建的未跟踪文件。
- `runs/` 被 Git 忽略，模型和试跑报告真实存在，但不会出现在普通 `git diff` 中。
- 用户最初要求只分析，之后已明确授权尝试观察补全；不要沿用最初的只读要求阻止这部分开发。
- 没有授权覆盖旧权重、替换线上模型或启动无限续训。需要继续实验时保持独立输出目录。
- 本会话没有使用子代理；不要为了交接自行展开并行代理审查。

## 给新会话的一句话

> 请先读 `docs/archive/training/handoff-observation-memory-2026-11-14.md`、`docs/archive/training/observation-memory-compare-32-2026-11-15.md` 和 `docs/archive/training/observation-memory-continue-64-2026-11-16.md`。事件记忆、终局和诺贝尔奖观察已补全；新旧观察各续训 32 轮后，补全观察模型在 128 场留出对战中 86 胜、40 负、2 平。补全观察模型再续训 64 轮到第 96 轮，对第 32 轮的 128 场留出对战为 56／71／1；新的第 64 轮复核中，96 对 64 为 68／59／1，64 对 32 为 63／64／1，均未证明明确优劣。激活 `pytorch` 环境并将 `src` 加入 `PYTHONPATH`；保留未提交改动。下一步可考虑跨训练种子复现，不要重新展开整个项目审查。
