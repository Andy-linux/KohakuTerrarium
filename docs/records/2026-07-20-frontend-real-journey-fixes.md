# 2026-07-20 前端真实使用路径修复记录

## Milestone 1：Terrarium graph 身份隔离与失败回滚

- 重复应用带 root 的 recipe 时，root 与普通角色统一分配 engine-global 唯一 ID，例如 `root` / `root_2`、`worker` / `worker_2`。
- output wiring 使用发送者所在 graph 作为同名逻辑角色的首选解析范围，避免第二份配方的 `alice_2 -> bob` 串到第一份 graph。
- fresh recipe 创建过程记录本次 graph 与 creature IDs；异常时只回滚本次对象，不扫描或删除其他并发 graph。
- 新增三条回归：两个 rooted recipe 共存、同名角色 graph 内路由、fresh recipe 中途失败精确回滚。

验证：

```text
pytest test_recipe.py test_output_wiring.py test_engine.py test_resume_engine.py
108 passed

ruff check (6 changed Python/test files)
All checks passed
```

远端同步：本地提交 `c5f2f343`；推送到
`codex/clean-deploy-refresh-20260719` 时 GitHub 返回 403，当前账号无上游仓库写权限。

## Milestone 2：默认模型设置链路

- 内置 preset 与用户 preset 均可显示“设为默认”，当前默认项显示默认状态。
- 请求使用 `provider/model` 选择器，避免同名模型跨 provider 误选。
- 设置成功后从完整 preset 列表重新绑定状态，避免先成功、随后又报失败。
- 新增 4 条 Settings 组件回归测试。

验证：

```text
SettingsPage.test.js
4 passed
```

本地提交：`73448784`。远端推送仍因 403 失败。

## Milestone 3：恢复编辑重跑与终止反馈

- 编辑/重跑 HTTP 返回完成且历史同步后，即使 WebSocket terminal 事件丢失，也会释放分支操作锁。
- interrupt、terminated、processing_end 统一收敛 processing、streaming、resync 与 branch lock。
- resync 达上限时显示错误并解除锁定，不再让会话永久卡住。
- 主动停止成功或失败均提供显式界面反馈。
- 自然终止和预算终止由后端发出结构化 `terminated` activity，前端显示具体原因。
- 会话列表按真实 creature 运行状态返回并映射 stopped session 为 idle。

阶段验证：

```text
后端定向回归
11 passed

前端 5 个相关测试文件
41 passed

ruff check
All checks passed
```

## Milestone 5：测试门禁稳定化

- recipe lifecycle 抽取后将两处旧测试 monkeypatch 路径更新到新模块。
- 两条整页/整面板动态导入冒烟测试稳定触碰 Vitest 默认 5 秒上限；
  仅为这两条重型导入用例设置 15 秒上限，未放宽全局测试超时。

验证：

```text
相关 API 旅程
9 passed

前端全量
82 files, 866 tests passed

前端生产构建
vite build passed
```

本地提交：`39053536`、`91e0d03a`；自然终止与会话状态补丁随下一提交固化。

## Milestone 4：全量门禁结构修复

- 首轮全量后端回归功能用例全部通过，但文件体积门禁发现
  `terrarium/engine.py` 为 1045 行，超过 1000 行硬上限。
- 将 recipe apply、精确回滚和 autosession 挂载抽到
  `terrarium/recipe_lifecycle.py`，engine 降到 991 行。
- 抽取后重新验证文件体积、recipe、engine 与 output wiring。

验证：

```text
首轮全量后端
13289 passed, 13 skipped, 2 file-size failures

抽取后相关门禁
1706 passed

ruff check
All checks passed
```
