# Official main baseline — 2026-08-02

- Upstream: `origin/main` at `5fc84629bfa4864a5ba28ee9a7de832a4639e1da`.
- Editable install: `G:\KohakuTerrarium\.venv` points at this feature worktree.
- Runtime dependencies: `pip check` clean; `mcp 1.28.1` satisfies `mcp<2`.
- Upgrade regression set: 301 passed (controller completion, Responses/WebSocket,
  resume/workspace, canonical history, elision and output wiring).
- Frontend: 951 tests passed; lint exited 0 with Windows CRLF warnings; production
  build exited 0 and left the worktree unchanged.
- Full backend collection: 13,726 tests. The first isolated run reached 8,801
  passed / 11 skipped before a reproducible Windows-only baseline failure.
- Root cause: `studio.attach.workspace_files._list_browse_roots()` calls
  `Path.exists()` for every drive letter. An unavailable mapped drive (`Z:` on
  this host) raises `OSError: [WinError 64]` instead of returning `False`, so all
  directory-browse callers fail before their requested path is handled.
- A later full-suite timeout was observed while an embedding model download was
  active. Re-evaluate it after isolating the drive-enumeration failure; do not
  treat an external model download as a passing offline test.

This record captures the unmodified upstream baseline. The Windows drive probe
will be fixed separately before role-feature development starts.
