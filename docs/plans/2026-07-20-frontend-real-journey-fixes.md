# Frontend Real-Journey Fixes Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 修复审计确认的四类高频真实使用缺陷：重复 Terrarium 的 root/角色隔离、默认模型设置、恢复后编辑重跑解锁，以及多角色终止状态反馈。

**Status:** 2026-07-20 已完成实现、两轮代码审查、后端全量、前端全量、生产构建、
相关 API e2e 与真实浏览器默认模型验证。

**Architecture:** 保持现有 API 形状兼容，优先修复状态与身份的作用域：recipe 实例内的逻辑角色名映射到 graph-scoped creature ID，创建过程增加精确回滚；前端使用 provider-qualified model selector；分支操作以 HTTP 结果、history 对账和 WS 终态三者共同收敛；终止结果通过既有 activity/notification 体系变成明确、可测试的用户状态。

**Tech Stack:** Python 3.12、FastAPI、asyncio、Vue 3、Pinia、Element Plus、Vitest、pytest、Playwright CLI。

---

### Task 1: Root 与同名角色的 graph 隔离

**Files:**
- Modify: `src/kohakuterrarium/terrarium/recipe.py`
- Modify: `src/kohakuterrarium/terrarium/output_wiring.py`
- Modify: `src/kohakuterrarium/terrarium/engine.py`
- Test: `tests/unit/terrarium/test_recipe.py`
- Test: `tests/unit/terrarium/test_output_wiring.py`
- Test: `tests/unit/terrarium/test_engine.py`

**Step 1: 写 root 重复启动失败测试**

新增测试：在同一 `Terrarium` engine 连续应用两份包含 root 的 recipe，断言两次都成功，root ID 分别为 `root` 与 `root_2`，且每个 graph 仅有一个 privileged root。

**Step 2: 运行测试确认红灯**

Run:

```powershell
G:\KohakuTerrarium\.venv\Scripts\python.exe -m pytest tests/unit/terrarium/test_recipe.py -k "two_rooted_recipes" -q
```

Expected: FAIL，第二次添加 `root` 抛出 duplicate creature ID。

**Step 3: 为 root 使用统一唯一 ID 分配**

在 `recipe.py` 中让 root 也调用 `_allocate_unique_creature_id(engine, "root")`；保留 recipe 内的逻辑身份 `root` 和 `is_privileged`，不依赖字面 ID 判断 root。

**Step 4: 写同名角色跨 graph 互传测试**

构造两个 graph，各自包含逻辑名 `alice`、`bob`；第二个 graph 的实际 ID 为 `alice_2`、`bob_2`。断言来自 `alice_2`、目标逻辑名 `bob` 的 output wiring 解析为 `bob_2`，不能解析到第一个 graph 的 `bob`。

**Step 5: 运行测试确认红灯**

Run:

```powershell
G:\KohakuTerrarium\.venv\Scripts\python.exe -m pytest tests/unit/terrarium/test_output_wiring.py -k "same_name_across_graphs" -q
```

Expected: FAIL，当前 `_resolve_handle()` 返回全局第一个同名 handle。

**Step 6: 实现 source-graph 优先解析**

调整 `OutputWiringResolver`：

- 先通过 source creature 定位 `graph_id`；
- 在同 graph 内按 `creature_id`、`name`、`agent.config.name` 匹配 target；
- 只有无法确定 source graph 的兼容路径才使用全局 fallback；
- `root` 继续通过 graph 内 privileged creature 解析。

**Step 7: 写 fresh recipe 失败回滚测试**

让 builder 或 root add 在创建中途失败，断言：

- 本次创建的 creatures 全部移除；
- 新 graph、environment、channels 不残留；
- 失败前已存在的其他 graph/creatures 不受影响。

**Step 8: 运行测试确认红灯**

Run:

```powershell
G:\KohakuTerrarium\.venv\Scripts\python.exe -m pytest tests/unit/terrarium/test_recipe.py tests/unit/terrarium/test_engine.py -k "rollback" -q
```

**Step 9: 实现精确事务回滚**

将 fresh graph 的 apply 包装成单次创建事务：记录本次 graph ID 与 creature IDs；异常时按逆序停止/移除本次 creatures，再清理本次 graph/environment；不得扫描删除并发任务创建的对象。

**Step 10: 运行 Task 1 定向测试**

Run:

```powershell
G:\KohakuTerrarium\.venv\Scripts\python.exe -m pytest tests/unit/terrarium/test_recipe.py tests/unit/terrarium/test_output_wiring.py tests/unit/terrarium/test_engine.py -q
```

Expected: PASS。

**Step 11: 提交**

```powershell
git add src/kohakuterrarium/terrarium tests/unit/terrarium
git commit -m "fix: isolate repeated terrarium graphs"
```

### Task 2: 默认模型设置真实前端路径

**Files:**
- Modify: `src/kohakuterrarium-frontend/src/components/settings/PresetEditor.vue`
- Modify: `src/kohakuterrarium-frontend/src/components/settings/SettingsPage.vue`
- Create: `src/kohakuterrarium-frontend/src/components/settings/SettingsPage.test.js`
- Test: `tests/unit/llm/test_profiles.py`
- Test: `tests/unit/api/test_identity_llm_mcp_routes.py`

**Step 1: 写三个失败的组件测试**

覆盖：

1. 内置 preset 的 view 模式也显示“设为默认”；
2. 选择 `openai/gpt-5.4` 时提交 provider-qualified `openai/gpt-5.4`；
3. API 成功后使用 `allPresets` 刷新 editor，只有成功消息，不出现 `ReferenceError` 或失败消息。

**Step 2: 运行测试确认红灯**

Run:

```powershell
npm run test -- --run src/components/settings/SettingsPage.test.js
```

Expected: 三条现有缺陷对应失败。

**Step 3: 修复入口和 selector**

- `PresetEditor` 的 default action 对 `view` 与 `edit` 都可用，只对当前 default 隐藏；
- `SettingsPage` 生成 `${provider}/${name}` selector；
- provider 缺失时才退回裸 name；
- 成功刷新使用 `allPresets.value`，按 provider/name 精确重绑 editor。

**Step 4: 验证后端 provider-qualified selector**

补后端测试，断言 `set_default_model("openai/gpt-5.4")` 持久化并解析为同一 provider，不被裸名称兼容逻辑改写。

**Step 5: 运行 Task 2 定向测试**

Run:

```powershell
npm run test -- --run src/components/settings/SettingsPage.test.js
G:\KohakuTerrarium\.venv\Scripts\python.exe -m pytest tests/unit/llm/test_profiles.py tests/unit/api/test_identity_llm_mcp_routes.py -q
```

Expected: PASS。

**Step 6: 提交**

```powershell
git add src/kohakuterrarium-frontend/src/components/settings tests/unit/llm/test_profiles.py tests/unit/api/test_identity_llm_mcp_routes.py
git commit -m "fix: make default model selection reliable"
```

### Task 3: 恢复后 edit/rerun 的终态对账

**Files:**
- Modify: `src/kohakuterrarium-frontend/src/stores/chat.js`
- Modify: `src/kohakuterrarium-frontend/src/stores/chat.branchOperations.test.js`
- Modify: `tests/e2e/test_api_creature.py`

**Step 1: 写丢失 WS terminal 的失败测试**

模拟 regenerate/edit HTTP 返回 `completed`，history resync 显示目标分支已落盘，但不发送 `processing_end`/`idle`。断言操作状态最终清理、processing 解锁、按钮可再次使用。

**Step 2: 运行测试确认红灯**

Run:

```powershell
npm run test -- --run src/stores/chat.branchOperations.test.js
```

Expected: FAIL，`branchOperationByTab` 仍非空。

**Step 3: 实现权威 history 对账**

当 HTTP 已接受并且 history resync 已确认新 branch/edited content：

- 清除对应 branch operation；
- 只在该 tab 没有其他 pending jobs 时清除 processing；
- 保留 WS terminal 路径作为快速收敛；
- resync 超过上限时也必须释放 branch-operation 锁并给出可见错误。

**Step 4: 修正过期 e2e 契约**

将 `tests/e2e/test_api_creature.py` 对 regenerate 状态的断言从旧 `regenerating` 更新为 schema 当前定义的 `completed`，继续执行后续 branch assertions。

**Step 5: 运行 Task 3 定向测试**

Run:

```powershell
npm run test -- --run src/stores/chat.branchOperations.test.js src/stores/chat.branch.test.js src/components/chat/ChatMessage.test.js
G:\KohakuTerrarium\.venv\Scripts\python.exe -m pytest tests/e2e/test_api_creature.py -q
```

Expected: PASS。

**Step 6: 提交**

```powershell
git add src/kohakuterrarium-frontend/src/stores/chat.js src/kohakuterrarium-frontend/src/stores/chat.branchOperations.test.js tests/e2e/test_api_creature.py
git commit -m "fix: reconcile restored branch operations"
```

### Task 4: Interrupt / Stop / 自然终止的用户反馈

**Files:**
- Modify: `src/kohakuterrarium-frontend/src/utils/api.js`
- Modify: `src/kohakuterrarium-frontend/src/components/shell/tabs/ConfirmStopDialog.vue`
- Create: `src/kohakuterrarium-frontend/src/components/shell/tabs/ConfirmStopDialog.test.js`
- Modify: `src/kohakuterrarium-frontend/src/stores/chat.js`
- Modify: `src/kohakuterrarium-frontend/src/stores/chat.uievent.test.js`
- Modify: `src/kohakuterrarium/core/agent_handlers.py`
- Modify: `src/kohakuterrarium/studio/sessions/lifecycle.py`
- Modify: `src/kohakuterrarium-frontend/src/stores/instances.js`
- Test: relevant unit files under `tests/unit/core`, `tests/unit/studio`, and frontend stores.

**Step 1: 写 Stop 成功/失败反馈测试**

断言：

- `stopActive()` 返回后端 `{status:"stopped"}`；
- 成功时弹出明确 success message，再 detach；
- 失败时弹出后端 detail 或通用错误，dialog 保持可重试。

**Step 2: 实现 Stop 反馈**

让 API 返回响应体；`ConfirmStopDialog` 使用 Element Plus message，并保持现有 `stopped` event 兼容。

**Step 3: 写 Interrupt 状态测试**

向 chat store 注入 `activity_type="interrupt"`，断言当前 tab：

- 清理队列与 branch operation；
- processing 关闭；
- 追加或触发一次明确“已中断”用户反馈；
- 不与 `processing_end` 重复提示。

**Step 4: 实现 Interrupt 反馈**

使用现有 notification store / chat system event，不引入新的全局弹窗体系。终态必须可区分 `completed`、`interrupted`、`stopped`、`failed`。

**Step 5: 写自然终止原因测试**

覆盖 max-turn、关键词和预算终止产生结构化 reason/status，并在 active-session payload 映射为非 Running 状态。

**Step 6: 实现结构化终止状态**

复用既有 activity/status contract，增加兼容字段而非破坏旧字段；前端 instances mapper 优先消费后端状态，缺失时才 fallback 到 Running。

**Step 7: 运行 Task 4 定向测试**

Run:

```powershell
npm run test -- --run src/components/shell/tabs/ConfirmStopDialog.test.js src/stores/chat.uievent.test.js src/stores/instances.test.js
G:\KohakuTerrarium\.venv\Scripts\python.exe -m pytest tests/unit/core tests/unit/studio -q
```

Expected: PASS。

**Step 8: 提交**

```powershell
git add src/kohakuterrarium-frontend src/kohakuterrarium/core src/kohakuterrarium/studio tests
git commit -m "fix: surface session termination outcomes"
```

### Task 5: 集成、浏览器回归与交付记录

**Files:**
- Modify: `docs/records/2026-07-20-frontend-real-journey-audit.md`
- Create: `docs/records/2026-07-20-frontend-real-journey-fixes.md`

**Step 1: 运行前端全量测试和构建**

Run:

```powershell
npm run test -- --run
npm run build
```

Expected: 0 failures，build exit 0。

**Step 2: 运行 Python 全量单元/集成测试**

Run:

```powershell
G:\KohakuTerrarium\.venv\Scripts\python.exe -m pytest tests/unit tests/integration -q
```

Expected: 0 failures。

**Step 3: 运行相关 e2e**

Run:

```powershell
G:\KohakuTerrarium\.venv\Scripts\python.exe -m pytest tests/e2e/test_api_creature.py tests/e2e/test_api_terrarium.py tests/e2e/test_api_settings.py tests/e2e/test_prog_studio.py -q
```

Expected: 0 failures。

**Step 4: 浏览器真实路径验证**

在当前分支启动临时服务，用 Playwright CLI 验证：

1. Settings 可将内置 `codex/gpt-5.6-terra` 设为默认并只显示成功反馈；
2. 两个含 root 的 Terrarium 可同时启动，active 列表和 graph 各自独立；
3. Interrupt/Stop 显示明确终态；
4. 恢复保存会话后 edit/rerun 能完成并释放操作锁。

测试产生的临时 sessions、默认模型变更和浏览器 artifacts 全部恢复/清理。

**Step 5: 请求独立代码审查**

以审计记录和本计划为 requirements，检查 graph 作用域、并发回滚、前端终态收敛与兼容性；修复所有 Critical/Important 反馈。

**Step 6: 写最终记录并提交**

记录准确命令、通过数量、浏览器证据、已知限制和远端推送结果。

```powershell
git add docs/records
git commit -m "docs: record frontend real-journey fixes"
git push -u origin codex/clean-deploy-refresh-20260719
```
