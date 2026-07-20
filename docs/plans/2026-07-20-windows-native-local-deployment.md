# Windows Native Local Deployment Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 将已修复的 KohakuTerrarium 部署为完全位于 G 盘、直接由 Windows Python/Node 运行的本地安装，并提供可随时使用的 Web、CLI、TUI 入口和官方预设。

**Architecture:** 保留旧的 dirty `G:\KohakuTerrarium\source` 作为用户工作副本，不覆盖其改动；将已验证修复分支导入干净的 `G:\KohakuTerrarium\KohakuTerrarium-source`，再把现有 Windows venv 以 editable 模式重新绑定到该目录。运行状态与官方预设继续统一存放于 `G:\KohakuTerrarium\config`，所有启动器显式设置 `KT_CONFIG_DIR`，Docker/WSL 不参与默认运行路径。

**Tech Stack:** Windows 10、PowerShell 7、Python 3.12 venv、uv/pip editable install、Node.js/npm/Vite、KohakuTerrarium CLI。

---

### Task 1: 固化 G 盘修复源码

**Files:**
- Preserve: `G:\KohakuTerrarium\source`
- Update: `G:\KohakuTerrarium\KohakuTerrarium-source`

**Step 1:** 确认旧 source 的 dirty 文件并记录，不执行 reset/checkout。

**Step 2:** 从本地已验证 worktree fetch
`codex/clean-deploy-refresh-20260719` 到 G 盘干净仓库。

**Step 3:** checkout 专用部署分支并确认 HEAD、工作树 clean、源码全部位于 G 盘。

**Step 4:** 提交部署计划并尝试推送专用分支；远端 403 时记录而不中断本地部署。

### Task 2: 重绑 Windows venv 并构建前端

**Files:**
- Update: `G:\KohakuTerrarium\.venv`
- Build output: `G:\KohakuTerrarium\KohakuTerrarium-source\src\kohakuterrarium\web_dist`
- Modify: `G:\KohakuTerrarium\bin\kt.cmd`

**Step 1:** 使用 `uv pip install --python ... -e "...[desktop]"` 将 Windows venv 重绑到 G 盘修复源码。

**Step 2:** 在 frontend 目录运行 `npm install`，再运行 `npm run build`。

**Step 3:** 更新 `kt.cmd` 的启动前校验与源码指向，保持 `KT_CONFIG_DIR=G:\KohakuTerrarium\config`。

**Step 4:** 运行 `kt --version --verbose`，断言 package path 和 git commit 都来自 G 盘修复分支。

### Task 3: 刷新官方预设与 Windows shims

**Files:**
- Update: `G:\KohakuTerrarium\config\marketplace`
- Update: `G:\KohakuTerrarium\config\packages\kt-biome`
- Create/update: Windows PATH shim files managed by `kt shims install`

**Step 1:** 检查 `kt-biome` 是否有本地修改；有修改则停止覆盖并保留。

**Step 2:** 运行 `kt marketplace refresh` 与非破坏性的官方包安装/更新。

**Step 3:** 运行 `kt shims install`，验证 `kt`、`kt-cli`、`kt-tui` 均可从 PowerShell 解析。

**Step 4:** 运行 `kt doctor`、`kt list` 和官方 creature/terrarium `kt info`。

### Task 4: 验证原生 Windows Web、CLI、TUI

**Files:**
- Runtime state: `G:\KohakuTerrarium\config\run`
- Logs: `G:\KohakuTerrarium\config\logs`

**Step 1:** 清理 stale daemon state，仅通过 Windows `kt serve` 启动 127.0.0.1:8001。

**Step 2:** 验证 `/healthz`、首页与设置/模型 API，并确认服务进程命令行来自
`G:\KohakuTerrarium\.venv\Scripts\python.exe`。

**Step 3:** 验证 `kt-cli --help`、`kt-tui --help` 和 picker 可解析官方预设。

**Step 4:** 确认没有 Kohaku Docker 容器，且本次部署未调用 WSL。

### Task 5: 最终记录与交付

**Files:**
- Create: `docs/records/2026-07-20-windows-native-local-deployment.md`

**Step 1:** 记录源码、venv、config、Web URL、官方预设和三种启动命令。

**Step 2:** 记录验证证据、旧 source 保留范围和远端推送状态。

**Step 3:** 提交最终记录并尝试推送专用分支。
