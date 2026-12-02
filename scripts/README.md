# 工具脚本

人工方案多答案 BC 小试：`python -m scripts.train_review_bc --source <原checkpoint> --dataset <审题目录> --verified <已核验方案目录...> --holdout <整题ID...> --anchor-replays <正常对局回放...> --output <新目录>`。只使用当前人工反馈对应的已核验合法路径，排除可选拆建军事循环；按模型输入去重并合并可接受动作，每题等量抽样。默认 10 个 epoch、每题每 epoch 抽 16 个状态、batch 8、LR 1e-5；包含示范局面与正常回放局面的原策略 KL 约束，不进行 PPO。价值头参数冻结，共享主干仍更新，报告正常局面价值漂移。保留整题验证和分开的正常回放漂移检查；第 0／1／3／最后一个 epoch 做不加控制器的回合目标链评测。必须使用不同父局的 anchor 回放并把同一父局所有分支放在同一侧；少量局部示范不代表完整棋力提升。另存 BC checkpoint，后续 PPO 必须重新初始化优化器，不能拿 BC Adam 状态当作 PPO 续训。

人工文字意见先整理为显式目标，再用 `python -m scripts.verify_review_plans --dataset <审题目录> --plans <目标JSON> --output <新目录>` 核验合法顺序、支付方式及实际回合结算。该步骤只生成候选方案与回放，不训练；“安全”仅指当回合无起义与缺粮，不保证最优、无腐败或长期安全。

在多答案 BC 入口追加 `--human-replays <完整真人对局...> --curated-datasets <旧人工标注目录...>` 可测试混合示范。只提取 metadata 指定真人座位的有选择动作，保留政治／事件／军事响应与结束回合；按照记录座位核验同时待决的事件，不假设列表第一位先响应。旧回放摘录按实际编码去重，显式人工纠错优先于同一观察下的旧实战动作；来源与重复数另存 provenance。每批固定 50% 真人、25% 旧 curate、25% 审题，整体更新预算不增加：默认仍 96 条／epoch、120 次更新；此时 `--per-case 16` 用来保持原总预算，六道审题实际各抽 4 条／epoch。两个真人父局等权，旧 curate 统一无放回轮转，所有来源的池用完才重洗。该模式仍保留整题留出与正常局面检查，完整对战另外进行。

新种子课程审题：`python -m scripts.generate_curriculum_review --output <新目录> --seeds 32`。双方从正常开局执行同一套经济准备规则，只用合法动作，不读取人工回放或训练模型；每个新种子最多取一个候选。题型为升级矿场、新建矿场、人口与高级生产岗位、农业、科研。筛选基本粮矿科条件及目标路径的当回合安全，保存完整前缀和奖励上下文；没有找到机会的种子记为未命中，不修改棋盘凑数。输出标为待审核、不自动训练。用 `python -m scripts.curate_lite web --dataset <该目录> --port 8766` 打开审题 Web；反馈写 reviews.jsonl，不生成动作标签。当前准备策略经济优先、军事偏弱，候选的战略合理性需人工审核。

课程部署打包：`python -m scripts.package_trusted_curriculum --dataset <可信题库> --output <新压缩包>`，包含 `src/`、`scripts/`、测试、题库和评估依赖的根目录 `battle.py`。夜间队列启动前会导入所有评估／统计入口并执行两局完整 CUDA 评估。已停止的队列可用原参数加 `--resume` 跳过训练冒烟、从 latest 恢复，并继续后续评估和统计；独立恢复锁拒绝重复启动。连接信息只保存在 Git 忽略的本地部署记录。

可信课程训练小试：`python -m scripts.train_trusted_curriculum --dataset <可信题库> --checkpoint <MC-2000> --output <新目录> --rounds 1000 --workers 8 --seed-base 12000000 --evaluations --control-checkpoint <control-2500>`。严格 CUDA、原奖励与起点 SHA 校验。每周期普通开局 1024 个、四类课程各 256 个有效决策；完整终局后计算目标再抽配额，不使用 witness 标签。恢复中盘奖励资格但不重复历史奖励；latest 每轮原子保存，100 周期留档。相同参数加 `--resume` 恢复。`scripts.run_trusted_curriculum_night` 负责 8 周期冒烟、正式 1000 周期与自动评估／长统计串行队列。此入口是两盘来源的 15 题可学习性小试，不冒称独立题库泛化或严格等预算 A/B。

可信课程冻结探查：`python -m scripts.evaluate_trusted_curriculum --dataset runs/analysis/keep/curriculum-v1/trusted-neighbors-v1 --checkpoint runs/analysis/keep/ore-reward-ab-from-mc2000/eval-2500-vs-start/mc-start-2000.pt --output runs/analysis/keep/curriculum-v1/trusted-neighbors-v1/mc2000-probe`。要求 CUDA，当前严格核对 MC-2000 起点的配置和 SHA；输出目录必须不存在。默认每处 4 次双方同模型自由续局，不更新参数、不强制投资；保存首步目标概率、前三个自己回合的逐步决策、接管后的经济账、完整回放和报告。原节点与变体按锚点配对策略种子，仍只有两个独立父局，不能作为正常开局棋力评估。人口题的目标计数仅指主动拉人，需另查是否随后投入经济。

人工回放邻近课程原型：`python -m scripts.build_trusted_curriculum_pack --output runs/analysis/keep/curriculum-v1/trusted-neighbors-v1`。默认使用 `tta/tta-69120.jsonl`、`tta/tta-87559.jsonl`，也可通过 `--replays` 指定。输出目录必须不存在。筛选人工座位在 I／II 时代的经济投资前节点，通过 1～2 个合法准备动作生成邻近变体；逐条核验回放、双方观察与合法动作、奖励里程碑上下文、当回合安全结算，以及随机策略完整续局。输出回放、上下文、manifest 和中文报告。**不生成最优动作标签，不训练，也不作模型棋力评估**；两盘的所有变体仍只有两个独立来源。正式 PPO 接管和学习效果尚须另行验证。

奖励诊断当前默认 `--food-mode reserve`，结合库存估算下一次普通结算的缺粮，建议输出到新的 `runs/analysis/keep/previous-experiments/reward-diagnostics-2026-11-08/reserve-report.json`。`balance`／`legacy` 保留历史公式对照；当前评分尚缺非矿业资产收益，仅供可选训练试验，不宜作为默认奖励。

奖励离线审计：`python -m scripts.diagnose_rewards --dataset runs/data/datasets/curation-pilot-2026-11-07 --model-report runs/data/datasets/curation-pilot-2026-11-07/selfplay-opening-compare-6000000-3.json --output runs/analysis/keep/previous-experiments/reward-diagnostics-2026-11-08/balance-report.json`。输出路径须未使用；默认扫描 0.01／0.03／0.1，`--food-mode legacy` 可检查旧的储备奖励公式。仅诊断，不训练；字段含义与限制见 [奖励诊断](../docs/design/reward-diagnostics.md)。

人工选招试验：`python -m scripts.curate_lite sample --checkpoint runs/experiments/lite-4m-log-v1-2026-11-06/checkpoint-iteration-8.pt --dataset runs/data/datasets/curation-pilot-2026-11-07 --seeds 4000004 4000005 4000006 --device cuda` 从模型对局采样不确定的局面。已有 JSONL 可用 `python -m scripts.curate_lite import --dataset runs/data/datasets/curation-pilot-2026-11-07 --replay path/to/game.jsonl --seed 4000010 --action-count 40` 导入指定动作后的决策点。`python -m scripts.curate_lite label --dataset runs/data/datasets/curation-pilot-2026-11-07` 逐题显示该座位的摘要及全部合法动作；输入序号选择、`v` 查看该座位完整观察、`s` 跳过、`q` 退出。标签只记录原始合法动作，不把重放 JSONL 喂给模型。

已有真人／模型对局的示范提取：`python -m scripts.extract_human_replay --replay tta/tta-87559.jsonl --dataset runs/data/datasets/human-87559-core-2026-11-09 --seed 87559`。要求回放元数据明确唯一 `human` 座位；逐步重放并核对每个动作唯一合法，仅从真人座位选择至少两种合法动作类别的决策，默认排除时代 IV，按时代与所选动作类别最多保留最早 4 条。输出座位隔离的 `positions.jsonl`／`labels.jsonl` 和记录入选、排除原因的 `human-replay-selection.json`；源回放只用于重建局面，不作为模型输入。`--max-per-group`、`--max-age` 可调；输出目录不能覆盖已有数据。入选只是**候选示范**，不是最优性证明；同一局全部保持同一来源种子，不能单独做训练／验证拆分。

合并已标数据：`python -m scripts.merge_curation_datasets --source runs/data/datasets/human-87559-core-2026-11-09 --source runs/data/datasets/human-vs-model-87559-review-2026-11-09 --source runs/data/datasets/curation-pilot-2026-11-07 --output runs/data/datasets/curation-combined-2026-11-09`。仅复制已有标签对应的局面，不纳入未标注模型样本；逐条验证合法动作、回放与座位，保留 `source_position_id` 分支关系及 `provenance.jsonl` 来源记录，`manifest.json` 统计来源和对局种子。输出目录必须不存在，源数据不变。合并集可由现有 `curate_lite train --dataset ...` 读取，但不同来源质量和密度不同，**当前没有自动训练或统一加权**；尤其同一对局的 105 条示范不能误作 105 局独立样本。

策略机会审计：`python -m scripts.diagnose_policy_opportunities --dataset runs/data/datasets/curation-combined-2026-11-09 --checkpoint runs/experiments/income-destroy-penalty-4m-32games-2026-11-08/checkpoint-iteration-128.pt --output runs/data/datasets/curation-combined-2026-11-09/iteration-128-policy-diagnostics.json`。只用当前决策座位的观察和合法动作评分，输出人工标签名次、概率、模型首选及可研究／变政体／劣势宣战机会；检查 checkpoint 词表中有军力、科技、白点和待决战争字段。统计只是这批非随机标签的诊断，不是泛化准确率，也不更新模型。

可选战争结算奖励：`scripts.train_lite --reward-mode income_v1 --war-culture-scale 0.001`。只在战争**实际结算**且产生文化转移时，按实转文化点数给赢家 `+scale×点数`、输家等额负值；不奖励军力数值或宣战动作，也不在未结算、平手及非文化转移战争上加分。默认 0，原训练配置／checkpoint 不变；此尺度仅供独立对照试验，尚无训练或棋力结论。

旧 405 万 checkpoint 尚无本局入选领袖／奇观名单的状态字段；用 `python -m scripts.curate_lite upgrade-state --checkpoint runs/experiments/lite-4m-log-v1-2026-11-06/checkpoint-iteration-8.pt --output runs/experiments/lite-4m-log-v1-2026-11-06/checkpoint-iteration-8-selection-v2.pt` 显式迁移到新词表，旧权重按字段名拷贝，新字段随机初始化、优化器重置，**不是一次训练或棋力提升**。旧 checkpoint 原样可用，仍按旧输入运行。将来正式模仿训练须用迁移后的 checkpoint；至少需要多个独立正常开局种子，否则整局留出验证会只剩少数急救标签参与训练。`train` 按对局种子分开训练／验证、低学习率拟合人工动作并另存 checkpoint；少量标签不能证明棋力提升。

省人工的试验入口：`python -m scripts.curate_lite sample-branches --dataset runs/data/datasets/curation-pilot-2026-11-07 --checkpoint runs/data/datasets/curation-pilot-2026-11-07/imitation-3epochs-selection-v2.pt --max-positions 6 --per-seed 2 --device cpu`。仅从已有人工开局标签出发，找模型首选与人工不同且分数差大的决策，让模型偏离一步后保存后续局面供人工纠错；同一来源只生成一次，重复运行不会重复入库。网页不展示模型推荐，可跳过不合理题目。分支保留来源种子，训练／验证须按来源对局分组；这些题不是独立对局，也不能单凭它们证明棋力提升。

检查模仿前后自博弈开局可用 `python -m scripts.compare_selfplay_openings --before runs/experiments/lite-4m-log-v1-2026-11-06/checkpoint-iteration-8-selection-v2.pt --after runs/data/datasets/curation-pilot-2026-11-07/imitation-3epochs-selection-v2.pt --seed-start 6000000 --seed-count 3 --opening-actions 40 --output runs/data/datasets/curation-pilot-2026-11-07/selfplay-opening-compare-6000000-3.json`。两版使用相同初始种子和座位采样种子，打到终局；报告前 40 个采样动作、动作类型和最后一步前的双方资源快照，不把完整重放作为模型观察。后续轨迹可能分叉，少量种子的终局分不能视为可靠棋力比较。命令不更新模型，也不覆盖已有报告。

临时开局过滤试验：`scripts.train_lite` 新增 `--init-checkpoint` 从现有模型权重**另起** PPO 实验（优化器重置，原 checkpoint 不覆盖），以及 `--opening-filter-actions 60`。仅在两人自博弈的前 60 个**全局**动作中，从候选集排除拆 `bronze` 和解散 `warriors`；若只剩被排除动作则保留原候选集以免卡局。过滤后的候选集连同采样 log 概率一起保存给 PPO 更新，保证新旧概率在同一支持集上；60 步以后不限制。旧数据文件和其他拆除／解散动作不受影响。报告记录过滤候选数及兜底次数。基线和训练后对 Random 的评估**不加过滤**，用于检查模型自身是否学会避开；只过滤采样并不会直接给坏动作负反馈，因此不能把训练局开局正常误读为无过滤棋力提升。续训需保持 `--init-checkpoint`、窗口和其他配置一致。

可视化标注：先在 `web/` 运行 `npm run build`，再从仓库根目录用含 PyTorch 与 FastAPI 的解释器运行 `python -m scripts.curate_lite web --dataset runs/data/datasets/curation-pilot-2026-11-07`，打开 `http://127.0.0.1:8765/curate`。页面复用游戏的牌列、手牌和玩家面板；“查看本局领袖／奇观与内政牌目录”可打开公开牌目录，右侧显示该座位全部合法原子动作。点击动作后确认才写入标签。服务只绑定本机回环地址，API 只返回该座位的观察、合法动作和公开牌目录，不传回放 JSONL；关闭终端即停止。
本机可运行 `./scripts/start_curation.ps1` 打开 87559 对局复核集；脚本检查数据、依赖、端口和前端构建，并打印完整 `/curate` 地址。解释器优先取当前会话的 `TTA_PYTHON` 环境变量，未设置时取仓库 `.venv\Scripts\python.exe`；也可用 `-PythonPath` 显式指定含 PyTorch／FastAPI／Uvicorn 的解释器，`-Dataset`、`-Port` 可切换数据集和端口。推理只走 CPU 时，装有 CUDA 的 PyTorch 也能使用 CPU。

收集正常开局示范：在同一 `/curate` 页面输入一个未用过的种子（默认 5000000），点击“开始／继续开局示范”，从开局为当前决策座位逐步选合法动作并点“确认并走这步”。每一步自动保存为该种子下的可重放局面和人工标签，再进入下一决策；可在想记录的首回合结束后停止，日后用同一种子继续。两位玩家都由标注者操作；换新种子开始另一局。这个入口记录人类走棋轨迹，不训练模型，也不强制“一铜”规则；旧的急救标签仍保留。网页离线标注与开局示范共用当前数据集。

`train_lite` 默认每轮写独立的 `checkpoint-iteration-N.pt`，`report.json` 记录路径。续训时 `--checkpoint` 指向最新轮文件，`--report` 指向原报告。`evaluate_lite` 可用新种子比较两个 checkpoint：分别对 Random 和互相轮换座位对战，输出 JSON；`--head-to-head-only` 跳过 Random，对应报告中的 `random_candidate`／`random_opponent` 为 `null`。

对战后的固定评测矩阵可运行 `python -m scripts.summarize_lite_evaluations --reports runs/match-a/report.json runs/match-b/report.json --output runs/evaluation-matrix.md`。脚本从逐场报告及其 JSONL 重放核对比分，输出双方胜／负／平、均分、最低／最高分、前 40／60 步建铜、宣战实际结算胜败、文化建筑工人、高产文化建筑、产文化奇观与 III 时代奇观；无法重放或比分不符会报错，不会默默漏计。重放仅用于评估审计，不送入模型。

Windows 长时间训练可加 `--prevent-sleep`，在训练进程存活期间阻止系统自动睡眠，但允许屏幕熄灭；进程结束后自动恢复。它不能防止手动睡眠、关机或合盖触发的系统策略，其他系统不支持此开关。
`evaluate_lite --output runs/my-eval/report.json` 默认把每场完整对局的可确定性重放 JSONL 存到 `runs/my-eval/report-replays/`，逐局路径见报告的 `replay`；可用 `--replay-dir` 改目录。单独运行 `battle.py` 时可加 `--record-dir runs/my-battle-replays` 保存已完成对局。重放供审计，不作为模型观察。

建矿动作的局面对照使用 JSON 配置。[`configs/mine-counterfactual.example.json`](../configs/mine-counterfactual.example.json) 是可提交的样例，复制为同目录的 `mine-counterfactual.json` 并填写自己的对战报告；正常配置已在 `.gitignore` 中排除。激活已安装 PyTorch 的 Python 环境后，从仓库根目录运行：

```text
python scripts/audit_mine_counterfactual.py --config configs/mine-counterfactual.json
```

先运行 `python scripts/audit_mine_counterfactual.py --config configs/mine-counterfactual.json --find-candidates 8`，可以快速列出最多 8 个“早期可建铜却建了其他建筑，终局矿产不超过 2”的候选局面，不运行后续对局。`report`、`run_index`、`action_index` 和 `rollouts` 都可以在 JSON 里修改；也可以用命令行参数覆盖配置。相对路径从仓库根目录解析。每次正式运行会在 `output_dir` 中自动生成带时间戳的新结果文件，控制台也打印路径。脚本从重放恢复指定动作前的完整状态，核对当时确实可建矿，并比较原动作与一项合法建矿动作。两支后续都使用报告中的双方权重及相同的逐座位采样种子；输出逐组文化分、终局矿产、胜负差和均值。把 `action_index` 设为 `null` 时，在候选模型终局矿产不超过 2 的局中，自动选前 80 个动作内首个可建矿而未建矿的决策。原始回放中记录的未来随机结果只适用于原动作序列，分叉后改用引擎自身的确定性随机流程。此分析只比较给定局面和后续策略的模拟结果，不等于历史对局的反事实真值，也不会更新模型。

农场、矿场和城市建筑科技的拿牌与使用统计使用独立脚本。复制 [`configs/civil-building-audit.example.json`](../configs/civil-building-audit.example.json) 为同目录的 `civil-building-audit.json`，把 `report` 指向已有的双人 `evaluate_lite` 报告；本机配置由 `.gitignore` 排除。从仓库根目录运行 `python scripts/audit_civil_buildings.py --config configs/civil-building-audit.json`。脚本逐场重放 JSONL，按候选模型／对手模型、建筑类别和具体科技输出“曾可合法拿牌、实际拿牌、研发、建造或升级放工人”的对局数与动作数，生成 JSON 和 Markdown 到被忽略的 `runs/`。统计包含 I～III 时代可拿取的科技，不包含开局自带的 A 时代科技；不会启动新对局或训练。类别的对局数按局去重，不能将类别内各牌的对局数直接相加。

`train_lite` 现在默认跳过初始及每轮 Random 评估；续训也默认跳过，旧报告评估保留，`random_eval_segments` 记录切换，不改变 checkpoint 的训练配置。若要恢复旧式 Random 对照，可显式加 `--random-eval`；`--no-random-eval` 仍可用。比较棋力优先另用 `evaluate_lite --head-to-head-only` 对不同 checkpoint 轮换座位评估。
长续训可加 `--checkpoint-every 8`，仅在第 8 的倍数轮及目标最后一轮保存 checkpoint；未保存轮仍写入 `report.json`，其 `checkpoint` 为 `null`。中断时从最近保存轮恢复，报告中尚未落盘的尾段会被丢弃并重跑，最坏需重跑 8 轮；该间隔不改变训练配置或评估间隔。
旧训练标准输出的 `Random wins X/Y` 文案实际统计的是**模型对 Random 的独胜**，对应报告字段 `evaluation.model_outright_wins`；新运行会显示 `model wins vs Random X/Y`。每场终局文化分见 `evaluation.runs[].scores`，按座位排列；用 `model_seat` 判断哪一侧是模型。
若累计训练范围扩展到旧评估种子，须在续训时另选与**全部目标训练种子**不重叠的新评估种子，并显式加 `--migrate-eval-seeds`；其他配置仍需相同。报告保留初始配置并追加 `eval_seed_migrations`，后续 checkpoint 保存新评估种子；旧 checkpoint 和历史评估不改。

新训练可显式传 `--numeric-mode signed_log1p_v1` 使用固定数值压缩，默认 raw 兼容旧实验。预处理模式保存在 checkpoint v2 中，续训不得切换。自博弈／评估失败自动存入 checkpoint 同目录的 `failures/` 后报错退出，不跳过失败局。

`train_lite` 新增 `--device cpu|cuda`（默认 cpu）、`--eval-every N`（默认 1，最后一轮仍评估），报告设备、同步阶段耗时和显存峰值；旧 CPU checkpoint 可用默认配置恢复。早期实测命令和准备边界见 [2026-11-06 训练实测手册](../docs/archive/training-runbook-2026-11-06.md)。

按实际需要加入资料核对、素材处理、对局运行和评估工具。脚本调用正式包中的规则，不另行实现一套游戏逻辑。

离线奖励诊断用 `python -m scripts.diagnose_rewards --dataset runs/data/datasets/curation-pilot-2026-11-07 --model-report runs/data/datasets/curation-pilot-2026-11-07/selfplay-opening-compare-6000000-3.json --science-weight 1.35 --output runs/analysis/keep/previous-experiments/reward-diagnostics-2026-11-08/new-report.json`。`--science-weight` 可试 1.2／1.35／1.5；仅分析已保存轨迹，不更新 PPO 或 checkpoint。现有尺度和误判见 [奖励诊断](../docs/design/reward-diagnostics.md)。
新版每步另报 `settled_corruption` 的实际矿／粮付款；`deltas` 不提前扣未来腐败，也暂不混入额外实付惩罚。
离线候选另报 `corruption_penalty` 和 `candidate_deltas`：默认实付矿／粮各扣 0.1，可通过 `--corruption-ore-weight`、`--corruption-food-weight` 扫描；纯势差 `deltas` 保持不变。相同默认系数已作为可选 `economic_v1` 训练试验接入，并非默认奖励。
完整两人 Random 对局可运行 `python -m scripts.diagnose_reward_games --seeds 0 1 2 --output runs/analysis/keep/previous-experiments/reward-diagnostics-2026-11-08/my-full-audit.json`；含每步势差、真实腐败付款、奇观完工和终局势函数归零校正，不进行训练。
小规模训练试验可用 `python -m scripts.train_lite --iterations 1 --games-per-iteration 1 --train-seed 7000000 --eval-seeds 7000100 --reward-mode economic_v1 --checkpoint runs/experiments/my-economic/checkpoint.pt --report runs/experiments/my-economic/report.json`；默认 `terminal` 路线保持原样。经济模式可调 `--economic-scale 0.03 --gae-lambda 0.95`，报告记录各座位势差、腐败扣分及目标／优势范围；另选路径，不覆盖原 checkpoint。仅为可运行性验收，未证明胜率提升。
囤积资源探针可用 `python -m scripts.diagnose_spending --checkpoint runs/data/datasets/curation-pilot-2026-11-07/imitation-3epochs-selection-v2.pt --seeds 6000000 6000001 6000002 --output runs/analysis/keep/previous-experiments/spending-diagnostics-2026-11-08/my-audit.json`；比较模型与 Random 在完整双人局中，结束回合时的库存、腐败和仍可选择的建造／生人口动作。不更新模型，不把完整 JSONL 当观察。
实际入账奖励探针可用 `python -m scripts.diagnose_income_rewards --seeds 0 1 2 --checkpoint runs/experiments/reward-compare-4m-terminal-cuda-2026-11-08/checkpoint-iteration-4.pt --device cuda --output runs/analysis/keep/previous-experiments/income-reward-2026-11-08/my-audit.json`。可重复 `--checkpoint` 比较模型；仅统计普通回合结算时实际入账的粮／矿与科技点增量，事件产出单列，行动牌等即时收益暂未覆盖；`--unit-scales` 是等权尺度扫描，不训练、不改模型输入。已有样本结果见 [奖励诊断](../docs/design/reward-diagnostics.md)。
可选收入奖励试验：`python -m scripts.train_lite --reward-mode income_v1 --income-scale 0.001 --checkpoint runs/experiments/my-income/checkpoint.pt --report runs/experiments/my-income/report.json`；默认仍是 `terminal`，另选路径，不覆盖旧 checkpoint。只在普通回合真实入账时给小额奖，不用终局归零的势差，也不叠加腐败罚分；按游戏时代粗分粮／矿／科技权重，暂未按训练轮数退火。当前 16 局对照未显示棋力收益，详见 [奖励诊断](../docs/design/reward-diagnostics.md)。

`income_v3` 可用 `--reward-mode income_v3` 选择：完整保留 `income_v2` 的普通回合粮／矿／科技实际收入权重和终局胜负奖励，另对农场、矿场科技每个座位首次抓取给 `0.5 × income_scale`，首次研发给 `1.5 × income_scale`。III 时代牌面科技两项奖励均乘 `0.3`，I、II 时代全额；默认 `income_scale=0.001` 时分别为 I／II 的 `0.0005`、`0.0015`，III 的 `0.00015`、`0.00045`。城市建筑、初始 A 时代科技、放工人不新增过程奖励；放工人后的实际收入仍按原规则每回合计算。每局报告在 `income_reward.progress_reward_totals` 和 `progress_event_counts` 分别记录两座位的抓牌／研发奖励与次数。`income_v1`、`income_v2` 的奖励定义不变；新试验应使用独立 checkpoint 和 report 路径。
可选 `--opening-bronze-bonus 0.02` 只用于 `income_v3`：每个座位在 A 时代选牌结束后的首个 I 时代内政回合，任意内政动作首次建造 `bronze` 时给一次 `+0.02`。判断按座位和首个 I 时代回合进行，不按全局动作数；该回合第 1～4 个内政动作均可触发。A 时代、之后的回合、其他建筑和重复建造都不给。默认 0，不改变既有实验；报告单列两座位的奖励次数和总额。数值只是待验证的实验尺度，需与无奖励分支换边对战，并核查开局建铜率和终局胜率。
开局专项 BC 可运行 `python -m scripts.train_opening_bronze_bc --source <源checkpoint> --output <新checkpoint> --report <新报告> --seed-start 7952000 --seed-count 300 --device cuda`。只生成两人局 A 时代到双方首个 I 时代回合结束的前缀，不跑全局；采样时临时给合法建铜动作加 logit 偏置，训练目标是所有合法建铜支付方式的总概率，并用源模型 KL 约束。末 20% 种子留出验证，报告另比较留出种子无偏置开局建铜次数。输出 checkpoint 不含采样偏置，后续完整对局应直接测模型本身；若要接 PPO，使用 `--init-checkpoint` 另开实验并重置优化器。设计与验收见 [专项 BC 记录](../docs/archive/training/opening-bronze-bc-2026-11-21.md)。
可在上述模式追加 `--early-destroy-penalty 0.03 --destroy-penalty-actions 60`：前 60 个全局动作内，每次主动 `Destroy` 给行动座位 -0.03；之后不扣，终局胜负奖励不变。默认惩罚为 0，旧实验和旧 checkpoint 不受影响；报告分别记录惩罚次数、惩罚总量。此项是待验证的训练试验，不是已证实的最优权重；建议新输出路径与无惩罚组对照。

从仓库根目录运行 `python -m scripts.measure_action_space --seeds 0 1 2 3 4 --output runs/analysis/action-space.json`，可用 Random 完整对局采样 2／3／4 人局的逐决策合法原子动作数量、阶段分布、峰值和跨局动作签名增长。输出中的索引签名省略牌列内容和牌面冗余元数据；同名实体可能合并。这只是样本覆盖，不是穷举全局动作表，也不读取完整 JSONL 作为模型观察。

运行 `python -m scripts.check_training_vocabulary --train-seeds 0 1 2 3 4 --eval-seeds 5 6 7 --output runs/analysis/training-vocabulary-check.json`，用显式状态路径与静态规则类别目录检查训练种子，再检查独立种子完整对局的**每一步**是否能转张量；报告失败字段、阶段和座位，有缺口时退出码为 1。这只检查 Random 可达状态的编码覆盖，不是模型对局或训练成绩。

运行 `python -m scripts.check_transformer_games --eval-seeds 12 13 14 15 16 --output runs/analysis/transformer-games.json`，复用训练种子 0～4 的词表，以固定初始化的**未训练**小模型完成多种子 2／3／4 人局；逐局记录完成状态、步数、阶段分布和最大合法候选数，失败时保存 JSONL。它只验证模型产生的状态能否继续编码、采样和执行，不代表策略强度。

运行 `python -m scripts.train_lite --iterations 1 --checkpoint runs/experiments/my-lite/checkpoint.pt --report runs/experiments/my-lite/report.json`，用 32 宽、4 头、1 层、约 8.1 万参数的模型先做两人自博弈：每个待决座位只读自己的观察和合法动作，终局独胜记 +0.5／败方 -0.5、并列记 0；用终局回报和旧价值构造优势，做一次按合法候选掩码的 clipped PPO 更新。默认每轮 1 局、1 epoch、批大小 8，不运行 Random 评估；需要时加 `--random-eval`。checkpoint 保存模型、优化器、词表和 PyTorch 随机状态，JSON 报告记录配置、种子、代码状态及每轮结果；两者均放在被 Git 忽略的 `runs/`。续训用相同路径加 `--iterations 2 --resume`，其中 `--iterations` 是累计目标轮数；新试验须选新路径，避免覆盖。默认 CPU 单线程，以便流程可重复；少量对局不构成策略强度结论。

更大规格的同一双头网络可用 `--width 256 --heads 4 --layers 4`（4,051,714 参数）；checkpoint 会保存架构，续训须保持相同规格，并使用独立输出路径。参数数目是共享场面编码器、候选策略分支与价值头的**总和**，不是策略和价值各有一份。
