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

远端同步：待本里程碑提交后尝试推送到 `codex/clean-deploy-refresh-20260719`。
