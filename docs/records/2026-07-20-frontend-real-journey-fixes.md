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

## Final verification：全量回归与真实浏览器

```text
后端 unit + integration
13304 passed, 13 skipped

相关 API 旅程
7 passed

前端全量
82 files, 869 tests passed

生产构建
vite build passed
```

Playwright 使用当前分支构建和 standalone 服务完成真实页面验证：

- Settings -> Models 可在内置 `codex/gpt-5.6-terra` 上看到并点击
  `Set as default`。
- 成功后显示 `Default model set to "gpt-5.6-terra"`，列表和详情同时刷新
  default 状态，没有后续失败提示。
- 随后通过同一路径恢复原默认 `codex/gpt-5.5`，成功提示与 default 状态均确认。
- 浏览器和临时 8012 服务均已关闭；未遗留运行实例或 Playwright 工作树产物。
- standalone 对 `/api/nodes` 的 404 是既有模式探测契约，
  `cluster.test.js` 明确覆盖该行为。
- 最终复审未发现 Critical、Important 或 Minor 遗留。
- 最终工作树 clean；8012、8100 无监听。5173 的监听属于
  `G:\视频编辑测试\omni-video-debug-workbench`，不是本次 Kohaku 进程，未干预。
- 专用分支为 `codex/clean-deploy-refresh-20260719`。每个实质里程碑均已本地提交并
  尝试推送；远端持续以 `Andy-linux` 身份返回 GitHub 403。

## Review fix 1：checkpoint 失败事务回滚

- 将最终 graph checkpoint 纳入 recipe apply 的异常事务边界。
- fresh graph 回滚时先解绑 Drive store，移除 session 映射，并关闭本次 engine
  自建 store；调用方传入的 store 只解绑、不越权关闭。
- 新增 checkpoint 写入失败回归，确认 graph、creature、session 注册均清空，
  session 文件可立即重新打开。

验证：`2 passed`，Ruff 通过。

## Review fix 2：远端与 cluster 运行状态

- 远端 session listing 使用已由 live refresh 更新的 `meta.running`，不再硬编码
  Running。
- cluster listing 的 running 按所有成员 `any(running)` 聚合，主成员停止但其他成员
  仍运行时保持 Running，全部停止后才显示 idle。

验证：`51 passed`，Ruff 通过。

## Review fix 3：终止事件真实 wire contract

- 将 `kind`、`reason` 加入 StreamOutput 的显式 metadata 白名单。
- 后端测试从真实 `OutputEvent -> StreamOutput` 路径确认两个字段进入 WS activity
  顶层。
- 前端测试改用真实 wire shape，不再依赖实际不会传输的嵌套 metadata。

验证：后端 `37 passed`，前端 `19 passed`；Ruff/ESLint 无错误。

## Review fix 4：resync 上限最后对账

- 重试达到上限时不再先清锁报错，而是执行一次 final canonical-history fetch。
- final fetch 已看到目标分支时按成功路径清理；仍缺失或抓取失败时才显示 stale
  错误并释放锁。
- final fetch 的 incomplete 路径不再安排多余 timer。

验证：相关 chat 状态机 `29 passed`；ESLint 无错误。

## Review fix 5：跨节点同名角色精确路由

- worker 的 output-wiring 转发载荷新增 `source_graph_id`，宿主机不再只按裸角色名
  选择目标。
- 多节点 creature cache 同时保留 `(graph_id, name)` 与
  `(graph_id, creature_id)` 精确索引；旧的裸名称索引仅用于无来源上下文的兼容调用。
- 宿主机仅在源 graph 所属 cluster 内查找目标；同一 cluster 内仍有多个同名目标时
  fail closed，不猜测、不跨会话发送。
- 宿主机向目标 worker 转发时附上 `target_creature_id`，目标 worker 以精确 ID
  投递，避免本机也存在同名角色时误选。

验证：相关 API、Laboratory、multi-node 与 output-wiring 单测 `91 passed`；
Ruff、`git diff --check` 通过。

## Review fix 6：graph scope 不允许兼容降级

- graph-scoped 跨节点事件遇到旧版单参数 resolver 时 fail closed，不再退回裸
  `target_name`。
- 只有原本就没有 `source_graph_id` 的旧调用保留单参数 resolver 兼容路径。
- 新增 resolver 层与 Terrarium emitter 层回归，确认混合版本不会把事件发给错误节点。

## Review fix 7：HTTP 传输不确定时以 canonical history 解锁

- edit/regenerate 遇到 timeout、502/504 等“可能已到达后端”的错误时，将操作标记为
  `transportUncertain`，保留乐观分支并继续 history 对账。
- canonical history 确认预期分支已落盘后，`transportUncertain` 与
  `httpCompleted` 使用同一成功收敛路径，释放 branch lock 与 processing 状态。
- 新增“HTTP timeout + 后端完成 + WS terminal 丢失”的完整 store 回归。

验证：跨节点相关 `38 passed`，chat 状态机 `140 passed`；Ruff、ESLint 无错误。

## Final gate follow-up：依赖图门禁

- 首轮完整后端回归的 13300 条功能测试均通过，但依赖图门禁拒绝
  `api.app` 中新增的函数内 `cluster_groups` 导入。
- 将该依赖移到模块顶层，保持运行时依赖图静态可审计。

验证：依赖图与 app factory `22 passed`；Ruff 通过。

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
