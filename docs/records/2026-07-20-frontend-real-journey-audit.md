# 2026-07-20 前端真实使用路径审计

## 审计快照

- 远端：`Kohaku-Lab/KohakuTerrarium`
- `origin/main`：`c9a892c7`（2026-07-20 已重新 fetch，无新增提交）
- 审计分支：`codex/clean-deploy-refresh-20260719`
- 审计提交：`9acbbf29`
- 审计范围：恢复会话后的编辑/重跑、设置默认模型、Terrarium 多角色传递与终止反馈、两个同模式会话的 root 冲突
- 方法：源码与接口契约核对、定向 Vitest/pytest/e2e、当前构建的浏览器只读烟测

## 结论

这四条路径没有在上一轮部署验证中被逐项审计或修复。当前状态如下：

| 路径 | 当前状态 | 用户影响 |
| --- | --- | --- |
| 恢复会话后编辑并重跑 / 重新生成 | 部分可用，仍有缺口 | 完整 v2 历史且 WS 正常时可用；终止帧丢失后 UI 可能永久保持处理中 |
| 设置默认模型 | 未修复 | 内置模型没有“设为默认”入口；同名模型会丢 provider；成功后还可能误报失败 |
| Terrarium 多角色传递、终止反馈 | 未修复 | interrupt/stop/自然终止缺少明确用户反馈；部分多角色动态和并行场景会丢消息或串线 |
| 两个同模式 Terrarium 会话 | 未修复，可稳定复现 | 第二个含 root 的会话报 `creature_id 'root' already exists`，并可能遗留半成品 graph |

## 1. 恢复会话后编辑并重跑

正常链路已经存在：

`ResumeSessionModal / SessionsListPage -> sessionAPI.resume -> fetchOne -> AttachTab -> chat history -> edit/regenerate endpoint -> Agent branch rerun`

定向测试中，恢复后 regenerate 的 programmatic e2e 可以执行成功。但有两个缺口：

1. 前端在 HTTP 返回 `completed` 后仍依赖 WS 的 `processing_end` / `idle` / error / close 清理 `branchOperationByTab` 和 `processingByTab`。若 HTTP 与历史同步成功、唯独终止帧丢失，页面会一直显示处理中，后续编辑和重跑按钮保持禁用。
2. 定向 regenerate 在找不到对应 `user_message` 时会静默返回，上层仍可能返回旧状态构造的 `completed`。部分同步、导入或损坏的 v2 历史可能出现“API 成功但实际没有新分支”。

现有 API e2e 还有一处契约过期：实现和 schema 返回 `completed`，测试仍期待 `regenerating`。

关键证据：

- `src/kohakuterrarium-frontend/src/stores/chat.js:2339`
- `src/kohakuterrarium-frontend/src/stores/chat.js:3523`
- `src/kohakuterrarium-frontend/src/stores/chat.js:3920`
- `src/kohakuterrarium/studio/attach/io.py:337`
- `src/kohakuterrarium/core/agent_messages.py:49`
- `tests/e2e/test_api_creature.py:785`

## 2. 设置默认模型

后端持久化和新 Agent 消费默认值的能力存在，但当前 Settings UI 有三处真实缺陷：

1. 内置 preset 被打开为 `view` 模式，而“设为默认”按钮只在 `edit` 模式显示。浏览器烟测选择 `codex/gpt-5.6-terra` 后，只出现 `Clone`，没有“设为默认”。
2. 前端提交 `preset.name`，没有提交 provider-qualified selector。`openai/gpt-5.4`、`codex/gpt-5.4` 等同名模型无法被可靠区分。
3. API 成功并重新加载后，代码访问未声明的 `presets.value`；真实状态变量是 `allPresets`。结果可能是先写入成功，再进入 catch 显示“设置默认模型失败”。

关键证据：

- `src/kohakuterrarium-frontend/src/components/settings/PresetEditor.vue:16`
- `src/kohakuterrarium-frontend/src/components/settings/PresetEditor.vue:194`
- `src/kohakuterrarium-frontend/src/components/settings/SettingsPage.vue:774`
- `src/kohakuterrarium-frontend/src/components/settings/SettingsPage.vue:831`
- `src/kohakuterrarium-frontend/src/components/settings/SettingsPage.vue:838`
- `src/kohakuterrarium/llm/profiles.py:166`

历史上的 `ModelSwitcher` 修复只针对已有会话内切换模型，不是全局默认模型。当前树中也没有 `SettingsPage.test.js` 或 `ModelSwitcher.test.js` 覆盖上述路径。

## 3. Terrarium 多角色传递与终止反馈

已确认的高频反馈缺口：

1. interrupt 成功后，后端已有 `interrupt` activity，但前端只用它清理队列，不显示“已中断”，因此与正常完成视觉上不可区分。
2. 整组 Stop 成功时，后端返回 `{"status":"stopped"}`，前端 API 丢弃响应体；页面只表现为卡片或标签消失。失败也只有 console 输出。
3. max-turn、关键词或预算导致的自然终止没有向 UI 传递终止原因；会话列表仍可能固定显示 Running。

另外确认两条多角色风险：

- 已连接聊天 WS 后热添加 sibling，现有 WS 不重新订阅，新角色可能实际执行但页面没有实时回复。
- 并行运行两份同角色名配方时，第二份的 `alice_2 -> bob` 可能解析到第一份 Terrarium 的 `bob`，造成跨会话串线。

关键证据：

- `src/kohakuterrarium/core/agent_event_loop.py:377`
- `src/kohakuterrarium-frontend/src/stores/chat.js:1932`
- `src/kohakuterrarium-frontend/src/stores/chat.js:2664`
- `src/kohakuterrarium-frontend/src/utils/api.js:693`
- `src/kohakuterrarium-frontend/src/components/shell/tabs/ConfirmStopDialog.vue:34`
- `src/kohakuterrarium/core/agent_handlers.py:503`
- `src/kohakuterrarium-frontend/src/stores/instances.js:185`
- `src/kohakuterrarium/terrarium/output_wiring.py:65`

## 4. 两个同模式会话的 root 冲突

当前版本可稳定复现：

1. 启动一个包含 `root:` 的 Terrarium recipe。
2. 保持第一个会话运行。
3. 再启动同一或另一个包含 `root:` 的 recipe。
4. 第二次请求返回 HTTP 400：`creature_id 'root' already exists`。

根因不是 workspace 路径或 session registry 重名。graph/session ID 使用 UUID，registry 也按 session ID 隔离；真正的问题是整个 engine 要求 `creature_id` 全局唯一，而 recipe 为每个 rooted Terrarium 都硬编码 `creature_id="root"`。普通角色已有 `_2` / `_3` 后缀分配，root 没走这套分配。

第二次创建不是事务性的：普通角色和 graph 可能已创建，添加 root 时才失败，因此会遗留无 root 的半成品 graph。

关键证据：

- `src/kohakuterrarium/terrarium/topology.py:28`
- `src/kohakuterrarium/terrarium/engine.py:359`
- `src/kohakuterrarium/terrarium/recipe.py:127`
- `src/kohakuterrarium/terrarium/recipe.py:157`
- `src/kohakuterrarium/api/routes/sessions_v2/active.py:117`
- `src/kohakuterrarium-frontend/src/components/shell/modals/NewTerrariumModal.vue:119`

## 验证摘要

- 默认模型后端/API 定向测试：15 passed；Settings API e2e：1 passed。
- 恢复/编辑/重跑前端定向测试：153 passed；Python 单元：99 passed；integration：1 passed；programmatic e2e：1 passed。
- root/多会话定向测试：Python 16 + 52 passed；前端 37 passed；另有只读最小探针稳定复现 root 冲突和半成品 graph。
- 多角色/终止定向测试：前端 156 passed；后端 5 passed；Terrarium API journey 1 passed。
- `tests/e2e/test_api_creature.py` 因仍期待旧的 `regenerating` 状态而失败；这也说明全量通过不能替代真实路径审计。
- 浏览器烟测：当前构建可打开 Dashboard 和 Settings；选择内置模型时确认没有“设为默认”按钮。standalone 模式按设计对 `/api/nodes` 返回 404，控制台会记录一条预期错误。

## 本次动作边界

本次只做审计、复现和记录，没有修改功能代码。建议按以下顺序修复：

1. root ID graph-scope 化并为创建失败补事务回滚。
2. 修复默认模型入口、provider-qualified selector 和 `allPresets` 刷新。
3. 建立明确的 Completed / Interrupted / Stopped / Failed 终态事件与 UI 提示。
4. 为 HTTP 完成但 WS 终止帧丢失增加状态对账与解锁兜底。
5. 增加两个 rooted Terrarium、并行同名角色互传、恢复后 edit/rerun、终止反馈的浏览器级回归。
