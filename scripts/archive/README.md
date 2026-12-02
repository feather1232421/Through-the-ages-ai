# 历史实验脚本

这里保留已完成实验的一次性转换入口，供复现旧 checkpoint 和报告使用。当前训练与对战仍从 `scripts/` 根目录运行。

- `fork_lite_terminal_gae.py`：从旧 `income_v1` 检查点分出纯终局 GAE 训练报告与权重。
- `upgrade_lite_observation.py`：将旧观察词表和权重迁移到新增事件记忆字段；使用方法见 [观察字段迁移记录](../../docs/archive/training/observation-memory-upgrade.md)。
