# 2026-07-19 清洁部署刷新记录

## 阶段 1：基线与计划

- 远端：`Kohaku-Lab/KohakuTerrarium`，`main`。
- 基线提交：`c9a892c737057ddbf40468c041b19a2061a8f7ff`。
- 项目版本：`2.0.0`。
- 工作分支：`codex/clean-deploy-refresh-20260719`。
- 运行时原则：沿用现有用户目录，不覆盖；本次使用仓库外隔离运行时目录，不提交密钥、OAuth、会话或日志。
- 远端分支创建/推送：GitHub API 与 `git push` 均返回 403；当前凭据对目标仓库没有写权限，继续保留本地专用分支并记录该限制。

## 阶段 2：部署资产同步

- 依据：`pyproject.toml` 版本 `2.0.0` 与 `.github/workflows/release.yml` 的 GHCR 命名规则。
- Compose 镜像已统一为 `ghcr.io/kohaku-lab/kohakuterrarium*:2.0.0`；AIO 修正为无 `-all` 后缀的官方镜像。
- host + worker 同机 Compose 增加 `/readyz` healthcheck，避免 worker 早于 Lab transport 就绪而连接。
- 英文/简体中文 Docker 与 systemd 指南、部署示例说明已同步到 2.0.0。
- 验证：四个 `docker compose -f ... config --quiet` 均通过；Docker daemon 尚未启动，尚未执行容器 pull/up。

## 阶段 3：Windows 文件浏览回归修复

- 单独复现了 `tests/unit/api/test_attach_routes.py` 与 `tests/unit/studio/test_workspace_files.py` 的失败：当前主机断开的 `Z:\` 网络盘在 `Path.exists()` 中抛出 `WinError 64`，并且单次探测会等待网络超时。
- 增加回归测试，确保不可访问盘不会进入浏览根目录；实现先使用 Win32 `GetDriveTypeW` 快速跳过无根/远程盘，再对本地/可移动盘做存在性检查，并捕获剩余 `OSError`。
- 验证：上述两组测试 `59 passed in 3.95s`，探测耗时从约 93 秒降至约 4 秒。

## 阶段 4：全量测试中的 Windows 稳定性修正

- 修复根因后全量 `tests/unit` + `tests/integration` 已运行到结束：`13285 passed, 13 skipped`，仅剩两个与业务无关的 Windows 测试稳定性问题。
- 将 session-index 时间门控测试从真实 1ms 睡眠改为可控单调时钟，消除套件负载下的竞态。
- 将编辑器测试中的 Unix `true` 替换为跨平台 Python 零退出命令；运行时行为未改变。
- 验证：两个回归点合计 `2 passed`，相关测试文件合计 `51 passed`；修正后的 unit/integration 全量复验 `13287 passed, 13 skipped`。

## 阶段 5：原生与 Docker AIO 部署

- 原生隔离运行时曾在 `127.0.0.1:8121` 前台启动并通过 `/healthz`、`/readyz`、`/api/lab/status` 与根页面冒烟，随后已停止并释放端口。
- Docker Desktop 已启动，engine `27.2.0`；直接拉取 GHCR `ghcr.io/kohaku-lab/kohakuterrarium:2.0.0` 返回 registry `unauthorized`，未写入或索取任何凭据。
- 使用 `uv build --wheel` 生成 `dist/kohakuterrarium-2.0.0-py3-none-any.whl`，基于 `docker/Dockerfile.all` 构建本地同名 `2.0.0` 镜像；首次启动发现 Windows CRLF 破坏 shell shebang，已在 AIO/client Dockerfile 构建阶段去 CR，并以 `.gitattributes` 固定 `*.sh` 为 LF。
- Compose 项目 `kt-clean-refresh` 已实际启动并保持运行：容器 `kt`、端口 `8001`、AIO lab 端口 `8100`，镜像 health `healthy`；live `/healthz`、`/readyz`、`/api/lab/status`、根页面均返回 200，Lab clients 显示 `local-1`。
- 容器持久卷中的默认模型已设置为 `codex/gpt-5.6-terra`；容器内 `kt doctor` 全部通过。未复制 API/Codex 密钥，实际模型调用仍需操作者在卷/环境中提供认证。
- Studio 相关 e2e 在修正过时分支断言后 `6 passed in 7.71s`。
- 收尾验证：6 个 Studio e2e `6 passed in 8.82s`；Ruff 全部通过；Black `1423 files would be left unchanged`；四份 Compose 配置通过；容器保持 `running|healthy`，`/healthz`、`/readyz`、`/api/lab/status` 均返回 200。
