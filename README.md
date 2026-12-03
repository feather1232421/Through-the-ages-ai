# Through the Ages AI

《历史巨轮》非官方开源项目。2～4 人可以用浏览器在同一台服务器上对局，终局后导出记录，逐步回看每位玩家当时的选择。Python 规则引擎同时用于真人对局、规则策略和 AI 自博弈实验。

## 和朋友开房

联机和本机热座共用一个程序。房主拿到 Windows 开服包（ThroughTheAgesHost-Windows-x64.zip）后，解压并双击 **ThroughTheAgesHost.exe**。把启动窗口显示的局域网地址发给朋友，大家在浏览器里注册这台服务器上的用户名和密码，加入同一房间，准备后开局。朋友无需安装客户端或填写邮箱。[开房、导出和回放说明书](docs/hosting.md)

单机游玩时，在大厅登录页点 **进入本机热座／本地测试**。要挑战 PPO，再从同一 Release 下载 `peace-sota.pt`，通过 **打开模型目录** 放入文件，回到网页选择 **Peace SOTA**。随机 AI 和规则 AI 随程序提供。

终局时点 **导出对局** 保存 JSONL。大厅里的 **载入对局回放** 可以逐步复盘。准备分享时可勾选 **导出时隐藏昵称**。回放包含完整牌序和隐藏手牌，分享前请和同桌玩家商量。

## 从源码开服

需要 Python 3.11 或更新版本，以及能运行项目 Vite 版本的 Node.js 和 npm。在仓库根目录执行以下 PowerShell 命令。Linux 或 macOS 可将 Python 路径换为 `.venv/bin/python`。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[web]"
cd web
npm ci
npm run build
cd ..
.\.venv\Scripts\python -m uvicorn tta.server.app:app --host 0.0.0.0 --port 8000
```

房主打开 `http://127.0.0.1:8000/`，朋友打开房主局域网 IP 的 8000 端口。服务器重启会清空进行中的对局，离开终局前请先导出。当前大厅适合可信朋友通过局域网或专用组网使用。

## 开发与研究

有多套 Python 环境或自己的模型目录时，将 [paths.sample.json](configs/paths.sample.json) 复制为 `configs/paths.json`。在私有副本中填写 Python、打包解释器、模型、审题数据和数据库的位置。相对路径以仓库根目录为准，Git 忽略私有副本。普通联机开房无需配置这些路径。源码服务仍接受 `TTA_WEB_AI_CHECKPOINT` 和 `TTA_DB_PATH` 覆盖配置。

- 本机热座和联机建房都可以逐座选择随机 AI 或规则 AI。带推理运行库的版本还支持在双人局选择开服电脑上的模型。安装权重见[开服与模型说明](docs/hosting.md)，修改网页见[网页开发说明](web/README.md)。
- 查询时代牌表、规则实现、训练设计和历史实验，见[文档导航](docs/README.md)。无界面对局可运行 `python battle.py --players 2 --seed 7`。
- 验证修改见[测试说明](tests/README.md)。数据来源与格式见[决策数据说明](datasets/README.md)。

### 构建 Windows 联机包

使用 Windows x64 Python 环境，在 `web/` 执行一次 `npm ci`，然后从仓库根目录构建。

```powershell
.\.venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python -m pip install -e ".[web]" pyinstaller
.\scripts\build_windows_host.ps1 -PythonPath .\.venv\Scripts\python.exe
```

如需同时发布权重，可额外传入 `-Config <模型配置文件>`，格式见 [release-models.example.json](configs/release-models.example.json)。脚本打印本次附件目录和 SHA-256。程序 ZIP 内含 CPU 推理运行库、玩家手册和许可，导出的每个 `.pt` 单独放在 ZIP 旁。

## 许可

代码与自制界面采用 [GPL-3.0](LICENSE)，版权 © 2026 feather1232421 及贡献者。项目发布的模型权重采用 [OpenMDW-1.1](MODEL_LICENSE)，来源见[模型说明](MODEL_NOTICE.md)。游戏原始规则书及卡图由原权利人持有。玩家回放的分享范围由贡献者另行确认。
