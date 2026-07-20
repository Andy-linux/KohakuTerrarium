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
