# 2026-07-22 Codex `python` 工具保留名修复记录

## 现象

使用包含 KohakuTerrarium 内建 `python` 工具的 Creature 调用当前 Codex 模型时，请求在生成前返回 HTTP 400：

```text
The function name 'python' is reserved for use by this model.
```

官方 `@kt-biome/creatures/general` 默认启用该工具，因此前端、CLI 和 TUI 只要使用相同模型都会触发。

## 根因与修复

`CodexOAuthProvider` 将注册表里的工具名直接写入 Responses API function schema。当前模型把 `python` 留给 provider 自有能力，不允许用户定义同名函数。

修复只作用于 Codex 传输边界：

- 出站 function schema：内部 `python` 映射为 `python_exec`。
- 出站历史：已保存的 `function_call.name=python` 同步映射，旧会话可继续使用。
- 入站调用：模型返回的 `python_exec` 在控制器看到之前恢复为 `python`。
- 名称冲突：若 Creature 已有真实 `python_exec` 工具，则保留它并为内建 Python 选择 `python_exec_2`。

注册表、官方预设、持久化消息和执行器均继续使用原名称 `python`。

## 验证证据

- 红灯：新增测试在修复前为 `2 failed, 6 passed`。
- 绿灯：聚焦测试 `8 passed`。
- LLM 单元测试：`679 passed`。
- Ruff：`All checks passed!`。
- `git diff --check`：通过。
- Windows daemon：`http://127.0.0.1:8001/healthz` 返回 `{"status":"ok"}`，进程为 `G:\KohakuTerrarium\.venv\Scripts\python.exe`。
- 真实模型：`@kt-biome/creatures/general` + `codex/gpt-5.5` 请求 Python 计算 `12345 * 67`，返回 `827115`。
- daemon 日志依次出现 `Native tool call [tool_name=python]`、`Running tool: python` 和 `Tool python: done`，HTTP chat 请求返回 200。

测试生成的 `graph_eb5bf71fe484` / `general_e47057eb` 会话已停止并删除。

## 交付约束

本修复仅保存在本地 Git 差异与补丁中，不推送 `Kohaku-Lab/KohakuTerrarium`。
