# Windows 原生本地部署记录

## Milestone 1：修复源码已固化到 G 盘

- 原生部署源码：`G:\KohakuTerrarium\KohakuTerrarium-source`
- 部署分支：`codex/windows-native-local-deploy`
- 当前基线：`95efb3db`
- 已包含此前完成的前端、会话恢复、终止反馈、重复 graph/root 与跨节点同名角色修复。
- 旧工作副本 `G:\KohakuTerrarium\source` 保留原状，其本地修改
  `package-lock.json`、`cli/serve.py`、`tests/unit/cli/test_serve.py` 未覆盖、未移动。
- 部署全程不使用 Docker/WSL 作为运行环境。
