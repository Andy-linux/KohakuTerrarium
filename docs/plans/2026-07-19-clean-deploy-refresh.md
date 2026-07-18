# 清洁部署与预设配置刷新实施计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**目标：** 基于远端 `main` 的最新提交，在隔离分支中同步可部署资产到 2.0.0，完成无密钥的默认 LLM preset 初始化，并通过本地服务、前端、Python 与 Compose 配置验证。

**架构：** 以 `pyproject.toml` 的版本、`.github/workflows/release.yml` 的 GHCR 命名规则和当前 `main` 为事实源，修正 Docker Compose/双语部署文档的漂移。源码验证使用 worktree 内的 editable Python 环境；运行时状态放在仓库外的隔离目录，避免覆盖现有用户会话与密钥。

**技术栈：** Python 3.10+、uv、pytest/ruff/black、Vue 3/Vite/Vitest、Docker Compose、FastAPI `kt serve`、YAML LLM preset。

---

### Task 1：建立可追溯的隔离基线

**Files:**
- Create: `docs/plans/2026-07-19-clean-deploy-refresh.md`
- Create: `docs/records/2026-07-19-clean-deploy-refresh.md`

**Step 1：** 从远端 `main` 克隆并在专用分支 worktree 上工作。

**Step 2：** 记录远端 HEAD、版本、发布镜像规则、当前工具链与 Docker daemon 状态；不读取或提交任何密钥。

**Step 3：** 用 `git diff --check` 验证计划与记录格式无误。

**Step 4：** 提交计划记录并推送专用分支；若远端权限拒绝，保留本地分支并记录准确错误。

### Task 2：同步发布镜像与部署文档

**Files:**
- Modify: `examples/deployment/compose-all.yml`
- Modify: `examples/deployment/compose-host-clients.yml`
- Modify: `examples/deployment/compose-distributed-host.yml`
- Modify: `examples/deployment/compose-distributed-client.yml`
- Modify: `docs/en/guides/deployment-docker.md`
- Modify: `docs/zh-CN/guides/deployment-docker.md`
- Modify: `docs/en/guides/deployment-systemd.md`
- Modify: `docs/zh-CN/guides/deployment-systemd.md`

**Step 1：** 将 Compose 示例统一到 `ghcr.io/kohaku-lab/kohakuterrarium*` 与 `2.0.0`；AIO 使用无后缀镜像，与 release workflow 的空 suffix 对齐。

**Step 2：** 给 host + worker Compose 形态显式使用 `/readyz` healthcheck，确保 worker 在 Lab transport ready 后再连接。

**Step 3：** 将双语部署文档中的示例、cosign 校验和升级说明从旧 1.5.0 更新到 2.0.0，并保持文档与 Compose 同源。

**Step 4：** 运行 `docker compose ... config`（不启动容器）并用精确路径搜索确认部署资产不再含旧镜像名/版本。

### Task 3：完成隔离运行时与 LLM preset 引导

**Files:**
- Create outside repository: `G:/KohakuTerrarium/KohakuTerrarium-runtime/`
- Do not commit: API keys, OAuth tokens, sessions, logs, generated `.venv/`

**Step 1：** 在 worktree 建立 `.venv`，执行 `uv pip install -e ".[dev]"`，不复用根目录中与本项目无关的环境。

**Step 2：** 执行前端 `npm ci`，再运行 `npm run format:check`、`npm run test`、`npm run build`，由构建流程生成 `src/kohakuterrarium/web_dist/`。

**Step 3：** 以 `KT_CONFIG_DIR` 指向仓库外的隔离运行时目录，设置无密钥的默认 preset `gpt-5.6-terra`，检查 `kt config llm list --all`、`kt config llm show gpt-5.6-terra` 与配置文件结构。

**Step 4：** 不猜测用户的供应商密钥；若环境已有可用认证，运行 `kt doctor`/`kt validate`，否则将认证缺口记录为待用户补充项。

### Task 4：清洁启动与分层验证

**Files:**
- Update: `docs/records/2026-07-19-clean-deploy-refresh.md`

**Step 1：** 运行 Python 单元、集成测试及 lint/format 检查；必要时运行涉及 serving、Studio、Lab 的 e2e 旅程。

**Step 2：** 使用隔离 `KT_CONFIG_DIR` 启动 `kt serve`，探测 `/healthz`、`/readyz` 与前端入口，确认服务可停止且无残留 PID 状态。

**Step 3：** 记录每项命令的退出码、测试计数、服务 URL、preset 状态和未完成的外部依赖；不把 API key 或 token 写入记录。

**Step 4：** 审计 diff（清晰性、完整性、行为风险），再次执行全量相关验证，然后提交并推送阶段记录。
