# 网页界面

前端使用 Vue 3、TypeScript 和 Vite，API 使用 FastAPI。浏览器展示当前座位的观察和合法动作，提交后由 Python 引擎校验并结算。朋友联机见[玩家手册](../docs/hosting.md)，布局见[网页界面设计](../docs/design/web-ui.md)。

## 开发运行

先在仓库根目录安装 Python 网页依赖，并在本目录安装前端依赖：

```powershell
.\.venv\Scripts\python -m pip install -e ".[test,web]"
Set-Location web
npm install
```

分别启动 API 和 Vite：

```powershell
# 仓库根目录
.\.venv\Scripts\python -m uvicorn tta.server.app:app --reload

# web 目录
npm run dev
```

Windows 下也可以在仓库根目录运行一键开发脚本：

```powershell
.\scripts\start_web.ps1
```

复制 `configs/paths.sample.json` 为 `configs/paths.json` 后，可用 `python_path` 指定解释器。显式 `-PythonPath` 优先，旧版 `configs/web-local.json` 也可作为后备。相对配置路径基于仓库根目录。例如：

```powershell
.\scripts\start_web.ps1 -PythonPath .venv\Scripts\python.exe
```

脚本在无新窗口的后台进程中启动 FastAPI、在当前终端运行 Vite，并在退出时清理后台服务。

## 课程候选审题

先用 `python -m scripts.generate_curriculum_review --output runs/analysis/keep/curriculum-v1/scripted-review-32 --seeds 32` 从新种子生成候选题（输出目录必须不存在），再运行 `python -m scripts.curate_lite web --dataset runs/analysis/keep/curriculum-v1/scripted-review-32 --port 8766`，打开 `http://127.0.0.1:8766/curate`。需要先在 `web/` 执行 `npm run build`。

包含 `review-mode.json` 的题库自动进入审题模式：查看现有棋盘、目标题型、自己的民政回合和最近准备动作，选择适合／可以等待／先补配套／局面不合理／不确定，并可填写备注。意见追加到该题库的 `reviews.jsonl`，支持修改后再次保存；不会写 `labels.jsonl`，不推进棋局，服务端也拒绝动作标注和开局示范写入。题目仍为未审核候选，不会自动加入 PPO。页面只展示当前决策玩家可见的信息。

## JSONL 对局回放

启动网页服务后，从首页点击“载入对局回放”，或直接打开 `/?replay=1`。选择一份由对局导出或 `scripts.battle_agents` 生成的 `.jsonl` 文件；页面沿用现有棋盘，以只读方式显示记录的局面。第 0 步是开局、每个后续步数对应一条已执行动作；“上一步”“下一步”逐步移动，输入步数后按回车或“跳转”，超过记录最大步数会定位到最后一步。可切换玩家视角查看各自手牌，日志显示截至当前步的动作。退出回放会清除服务端暂存的这份记录；无需账号。

本地示例回放位于 `runs/analysis/keep/v5/replays/battle-1000-vs-source-16-replays/seed-8220000-rotation-0.jsonl`，另有同种子的 `income-v5-500-vs-source-seed-8220000-rotation-0.jsonl`；两者均在 Git 忽略的目录内，不随仓库分发。回放读取的是记录中的动作，使用当前规则引擎逐步重建局面；若后续规则改动导致旧记录无法重放，会显示导入错误。

生产构建验证：

```powershell
npm run build
```

构建产物位于忽略提交的 `web/dist/`。存在该目录时，FastAPI 根地址也会直接提供构建后的页面。
