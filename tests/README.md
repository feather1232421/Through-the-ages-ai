# 测试

`test_ai_reward_diagnostics.py` 独立验证奖励探针的库存／消费阈值、普通粮食结算、建矿和拆建循环、科技权重、真实实验室建造、奇观完工连续性及终局势函数校正；不混入引擎规则测试，未验证训练收益。
`test_ai_reward_games.py` 用固定种子完整 Random 对局核对实付腐败漏计、奇观完工与终局校正，不属于引擎规则测试。
`test_ai_income_rewards.py` 独立验证普通回合真实粮／矿／科技点入账、事件产出隔离和等权尺度探针；离线探针本身不更新模型。
同文件另验证可选 `income_v1` 的时代权重、终局胜负奖励保留和逐局回报记录；默认训练仍为 `terminal`。
`test_ai_lite_train.py` 另核对可选经济奖励的跨座位间隔汇总、GAE／价值目标、终局胜负奖励保留与势函数归零；默认终局训练仍按原路径运行。
`test_ai_spending_diagnostics.py` 检查完整 Random 囤积探针的结束回合统计与合法发展机会计数；需 PyTorch 环境，普通环境缺依赖时跳过。

`test_ai_curation.py` 独立验证可重放局面、指定动作前缀导入、非法／重复标签拒绝、按对局种子隔离验证集、模仿训练、独立 checkpoint，以及一步偏差题目的来源和去重；不混入引擎规则测试。

`test_ai_curation_web.py` 验证本机可视化标注 API 仅返回决策座位观察与合法动作、拒绝非法／重复标签，以及从开局逐步示范和中断恢复。
`test_ai_compare_openings.py` 验证同种子自博弈的开局摘要只取座位编码和所选合法动作，并拒绝不同输入词表的 checkpoint 对照。
`test_ai_lite_train.py` 另验证前 60 步只过滤指定铜矿／战士动作、候选集兜底、过滤采样与 PPO 旧概率一致，以及从现有模型权重另起实验而不覆盖旧 checkpoint。

`test_ai_selection_migration.py` 验证公开领袖／奇观名单进入新状态 token，旧 checkpoint 仍按旧词表推理，显式迁移按字段名保留旧 embedding。

`test_ai_training_preparation.py` 独立覆盖数值压缩、大数与非有限数、非数值张量不变、checkpoint 预处理版本，以及自博弈／评估异常与限步的 JSONL 重放归档。

训练准备测试单独放在 `test_ai_lite_train.py`，不混入引擎测试：覆盖 CPU／可用 CUDA 的张量一致性、PPO 更新、模型／优化器／RNG 恢复后再更新、评估间隔与续训、不可用设备拒绝。CUDA 不可用时仅跳过 GPU 用例。

规则实现后，重点验证合法/非法动作、关键结算、不同人数规则、信息可见性，以及记录重放与状态恢复一致性。

小型固定对局样例可以随测试提交；大量自对弈数据放入本地 `runs/`。

等待牌列推进、奇观建造或领袖过期的限步测试使用模块内具名 `MAX_*` 常量，并在未达到目标时提供具体失败说明。这些数值只是防止测试卡住的保护上限，不属于游戏规则；固定重复采样次数、人数及奇观阶段数等循环不套用此约定。领袖与奇观测试按机制归档，不再为每张牌单独建文件。

pytest 是项目的测试运行器，也可直接运行 unittest 风格用例。当前覆盖A～III科技和行动牌、全部时代奇观阶段建造及已接入效果、A领袖、标记支付／守恒、幸福／起义／生产、2～4人数差异、信息隐藏、非法动作原子性、Human／Random、回退、JSONL及Web API。最新测试数量和能力边界统一记录在[当前状态](../docs/README.md)；旧日期快照的数量不是当前基线。首次安装开发测试依赖：

```powershell
.\.venv\Scripts\python -m pip install -e ".[test]"
```

从仓库根目录运行：

```powershell
.\.venv\Scripts\python -m pytest
```

批量 Random 与信息隔离的定向测试：`python -m pytest tests/test_battle.py tests/test_ai_public_encoding.py -q`。AI 状态／动作 schema 契约测试独立于引擎规则测试，位于 `tests/test_ai_state_schema.py` 和 `tests/test_ai_action_schema.py`；可选 PyTorch 原型及 lite 训练测试：在已装 PyTorch 的环境中运行 `python -m pytest tests/test_ai_state_schema.py tests/test_ai_action_schema.py tests/test_ai_transformer.py tests/test_ai_tensorization.py tests/test_ai_lite_train.py tests/test_training_vocabulary_check.py tests/test_transformer_game_check.py -q`；普通 `.venv` 未装 PyTorch 时这些模块会跳过。完整回归与前端构建的最新实测日期、数量见[当前状态](../docs/README.md)。

联机平台测试用 pytest 的 `tmp_path` 为账号库创建独立的 `accounts.sqlite3`，测试账号不会写入正常游戏的 `data/tta.sqlite3`。若通过 `--basetemp` 指定仓库内不同名称，每次运行都会留下对应的临时目录；希望避免仓库根目录堆积时，可在 PowerShell 中把它指向系统临时目录：

```powershell
.\.venv\Scripts\python -B -m pytest -q -p no:cacheprovider --basetemp "$env:TEMP\tta-pytest"
```

网页校验在 `web/` 中运行 `npm run build`，同时执行 Vue TypeScript 检查与生产构建。说明文字测试核对关键语义和实现范围，可忽略空格／非关键措辞；真实支付、奖励归属、平手、限次、拒绝重复等仍由规则测试验证，不能为适配文案而放宽规则断言。
