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
