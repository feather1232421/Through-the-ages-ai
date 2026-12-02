# Through the Ages 决策数据 · 本地整理稿 0.1

本集收录双人《历史巨轮》的决策局面，保存行动方当时可见的状态、全部合法动作和来源记录。使用者可自行选择研究问题、样本和划分方式。文件中没有预设 train、validation 或 test。精选复盘题作为独立备选材料留在工作区。

## 内容

| 来源集合 | 内容 | 动作含义 |
|---|---|---|
| legacy-690 | 现有牌堆观察版本的 690 条记录，含 519 条真人、93 条人工 curate、78 条已复核计划步骤 | 保留原标注，可有多个被接受的动作 |
| economic-decisions | 真人一段连续的五步经济计划、两个经过规则和冻结 PPO 配对续弈的分叉 | 真人动作是实战记录；配对标签反映指定后续策略下的有限实验 |
| rule-openings | 256 个规则生成的开局决策点 | 保存完整合法选项 |
| planning-decisions | 从模型对局里筛出的 127 个经济决策点 | 记录原局选招和筛选器找到的部分可比较选项 |

## 如何读取

用 Python 标准库 gzip.open("decisions.jsonl.gz", "rt", encoding="utf8") 逐行读取，每行是一个 JSON 对象。manifest.json 给出记录数、来源数与文件 SHA-256。读取整理好的包无需原始回放、模型权重或 GPU。

- id 是当前编码下，对 state、candidates 和 actions 的有序组合计算的 SHA-256；相同决策的来源保存在同一条记录的 provenance 数组。
- state 包括 public、players、private，按行动方观察编码。actions 是引擎动作，candidates 是同一顺序的候选特征。所有索引从 0 开始。
- provenance 每项有 collection、source 和 parent_id。能追溯时另给 seat 与 cut；cut 为该决策前全局已经执行的动作数。部分旧人工标注和复核计划仅保留原始 case 与父局分组。
- observed_index 是原局实际动作，annotated_indices 是来源接受的动作，alternative_indices 是筛选器列出的合法备选。字段缺省表示该来源未提供。配对题另有 alternative_index，两种续弈策略下的 margin_deltas 都按“替代首步减实战首步”的终局净胜分差记录。少数样本上的收益不代表普遍最优。
- parent_id 可用于按父局分组，例如同一真人对局的连续五步共享同一组；同座位的不同决策和同一牌序的换座回放会相互关联。历史公开或重复用于模型开发的局面也可能已被模型见过。

## 本地维护

从仓库根目录运行 python -m scripts.build_decision_dataset，默认输出到 runs/datasets/decisions-v0.1-draft。重建需本地已有源数据和项目依赖，另存时用 --output 指向新目录。导出时校验原包摘要、规则开局回放摘要，并恢复新增局面核对合法动作。

这是本地草稿。公开发布的范围、数据许可和玩家贡献条款待确定。
