# Windows 原生本地部署记录

## Milestone 1：修复源码已固化到 G 盘

- 原生部署源码：`G:\KohakuTerrarium\KohakuTerrarium-source`
- 部署分支：`codex/windows-native-local-deploy`
- 当前基线：`95efb3db`
- 已包含此前完成的前端、会话恢复、终止反馈、重复 graph/root 与跨节点同名角色修复。
- 旧工作副本 `G:\KohakuTerrarium\source` 保留原状，其本地修改
  `package-lock.json`、`cli/serve.py`、`tests/unit/cli/test_serve.py` 未覆盖、未移动。
- 部署全程不使用 Docker/WSL 作为运行环境。

## Milestone 2：Windows venv 与前端已重绑

- Windows venv：`G:\KohakuTerrarium\.venv`
- editable source：
  `G:\KohakuTerrarium\KohakuTerrarium-source\src\kohakuterrarium`
- Python：3.12.10
- 前端依赖已在 G 盘源码目录安装，Vite production build 通过；
  `src\kohakuterrarium\web_dist\index.html` 已刷新。
- `kt --version --verbose` 显示 source checkout、G 盘 package path 与
  `codex/windows-native-local-deploy` 分支，源码工作树 clean。
- npm 报告当前系统 Node 22.12.0 低于部分开发工具声明的 22.13.0，但 production
  build 成功；未执行会引入 breaking changes 的 `npm audit fix --force`。

## Milestone 3：官方预设与 Windows 命令入口

- 官方 marketplace 已刷新。
- `kt-biome` 从旧提交 `b048425b` 事务更新到官方 main
  `06052d91`，版本由 2.0.1 更新为 2.0.2。
- 官方内容：7 个 creatures（general、bounded_general、swe、researcher、
  music、video、diagrammer）和 4 个 Terrariums（swe_team、
  pair_programming、deep_research、auto_research）。
- `G:\KohakuTerrarium\bin` 已位于用户 PATH。
- Windows 命令：
  - `kt` -> `G:\KohakuTerrarium\bin\kt.cmd`
  - `kt-cli` -> `G:\KohakuTerrarium\bin\kt-cli.cmd`
  - `kt-tui` -> `G:\KohakuTerrarium\bin\kt-tui.cmd`
- 三个 wrapper 均显式设置
  `KT_CONFIG_DIR=G:\KohakuTerrarium\config`，不读写 WSL 文件系统。

## Milestone 4：daemon runtime 路径修复

- 首次原生启动发现 server 进程虽来自 G 盘 Windows venv，但
  `serve` 的 PID/state/log 仍硬编码到
  `C:\Users\Lin\.kohakuterrarium\run`。
- 将 `cli/serve.py` 的 `RUN_DIR` 改为 `config_dir() / "run"`，使 daemon
  lifecycle 与 `KT_CONFIG_DIR` 使用同一配置根。
- 新增回归测试，覆盖 PID、state、log 四个路径。
- 验证：CLI 单测 `171 passed, 3 skipped`；Ruff 与 dependency graph
  import hygiene 通过。
- 旧 `C:\Users\Lin\.kohakuterrarium` 内容未删除，避免误删历史状态；新 daemon
  不再向其中写入 runtime 文件。

## Milestone 5：原生入口验收

- Windows standalone daemon 正在运行：
  - URL：`http://127.0.0.1:8001`
  - PID：54772
  - executable：`G:\KohakuTerrarium\.venv\Scripts\python.exe`
  - state：`G:\KohakuTerrarium\config\run\web.json`
  - log：`G:\KohakuTerrarium\config\run\web.log`
- `/healthz` 返回 `{"status":"ok"}`，首页返回 HTTP 200 并包含 Vue `#app`
  挂载点。
- Playwright 真实浏览器验收：
  - 页面标题为 KohakuTerrarium；
  - New creature 对话框显示全部 7 个官方 creature；
  - New terrarium 对话框显示全部 4 个官方 recipe；
  - standalone 探测 `/api/nodes` 的 404 为现有模式契约，不影响页面。
- package refs 已由 Windows Python 解析到 G 盘：
  - `@kt-biome/creatures/general`
  - `@kt-biome/terrariums/swe_team`
- `kt-cli --help`、`kt-tui --help` 通过；Docker 当前无运行中的容器，本次部署
  未调用 WSL。

## 日常启动命令

```powershell
# Web 前端：已在后台运行
kt serve status
start http://127.0.0.1:8001

# 停止 / 重新启动前端
kt serve stop
kt serve start --host 127.0.0.1 --port 8001

# Rich CLI
kt-cli
kt-cli @kt-biome/creatures/general

# Textual TUI
kt-tui
kt-tui @kt-biome/creatures/general

# 也可使用统一入口
kt cli
kt tui
```
