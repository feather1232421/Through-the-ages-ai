# 文档导航

开服、邀请朋友和保存对局请看[玩家手册](hosting.md)。修改前端或运行本机模型座位，先读[网页开发说明](../web/README.md)。

## 逐卡资料

[时代 A](cards/age-a.md) · [时代 I](cards/age-i.md) · [时代 II](cards/age-ii.md) · [时代 III](cards/age-iii.md)。各表列出卡牌数量、费用、效果及已知实现边界。[项目范围](scope.md)和[资料来源](reference-sources.md)说明所采用的游戏版本。

## 引擎与网页

- [架构](design/architecture.md)与[玩家版图](design/player-board.md)介绍公开信息、私有观察与标记。
- [首轮](design/opening.md)、[时代切换](design/age-transitions.md)和[内政行动](design/civil-actions.md)说明结算顺序。
- [网页界面](design/web-ui.md)、[Agent 与回退](design/agents-and-undo.md)和[测试说明](../tests/README.md)列出开发入口。

## AI 与实验

从[训练设计](design/ai-training.md)、[奖励口径](research/reward-overview.md)及[模型审查](research/model-audit-2026-11-25.md)进入。v5 对战见[分支实验](research/income-v5.md)。回放提取后的决策样本见[数据说明](../datasets/README.md)。文中 `runs/` 路径指向本地实验产物，需要自行生成或单独取得。

[引擎实现快照](implementation-snapshot.md)、[训练结果记录](research/training-results.md)与[历史归档](archive/README.md)保留各阶段的结果和已知限制，阅读时请留意日期。
