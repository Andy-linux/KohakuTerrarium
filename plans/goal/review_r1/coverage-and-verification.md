# Coverage and verification audit

## Tree reviewed

- Baseline commit: `f3ad97e44bf7693d33b144f6e19ab30d1d97e127`
- Tracked modified files reported by Git: 141
- New untracked files reported by Git: 142
- Tracked diff stat at audit start: approximately 6,535 insertions and 275 deletions
- Plans are ignored by `.gitignore`, so this report is intentionally outside normal `git status` output.

## Checks performed by this review

### Passed

- Direct source inspection across Drive domain/repository/manager/runtime/topology/service, Studio settings/catalog, API/L4, Laboratory transport, slash-command aggregation, Rich/TUI/plain CLI, frontend stores/components, and persistence cleanup.
- `git diff --check` completed without whitespace errors.
- `.venv/Scripts/python.exe -m compileall -q src/kohakuterrarium tests` completed successfully.
- Focused Ruff check passed for:
  - `src/kohakuterrarium/terrarium/drive/`
  - Studio Drive settings/catalog
  - live Drive API routes
  - saved Drive API route
- New Drive Python files inspected remain below the 600-line project guideline; largest observed was `policy.py` at 599 lines.
- Recipe/config boundary was rechecked: no Drive runtime/registration/seed schema was added to `TerrariumConfig`; recipe references are lifecycle reconciliation only.

### Could not be independently rerun

The current `.venv` and default Python environment lack at least:

- `annotated_types`
- `annotated_doc`

Therefore pytest collection cannot be trusted in this audit environment. This review does **not** independently confirm the implementation-notes claims of 12,460 unit passes, 165 integration passes, 50 selected E2E passes, or 755 frontend tests. Those claims may be accurate for the worker's prior environment, but they must be rerun after fixes in a complete environment.

## Coverage gaps confirmed by inspection

The existing large test addition did not prevent several boundary failures. The list below highlights major cross-boundary gaps and is **not exhaustive**; every retained item in `findings.md` has its own mandatory regression-test section, and all of those tests are required.

### Security and API

- L4 required anonymous saved-session access.
- L4 optional anonymous operator elevation.
- Cross-session ID probing/mutation for every Drive route.
- Progress/delivery history ACL.
- Peer-worker APP control-plane rejection.

### Runtime and repository

- Initial `readiness=False` admission.
- Target creature/graph membership validation.
- Deep mutation isolation in memory repository.
- Proposal persistence and stale-revision approval.
- Runtime byte limits for every payload.
- Explicit-store session attach and topology merge/split.
- Idempotency preservation across topology movement.
- Persistent merge audit/progress cardinality.
- `group_wire` topology drain.
- Sidecar deletion/recreation.
- Future/invalid schema version and interrupted migration destination.
- Stable assigned-creature recovery after cold resume.
- Fencing integration, not only helper-unit behavior.

### Settings/registrations/commands

- Registration option application and invalid-option rejection.
- Manifest/implementation schema compatibility.
- Real installed package importability.
- Concurrent settings writers.
- L4 two-engine apply semantics.
- API/Lab `/goal` and `/drives` through the real live registry/context.
- Alias collision and plugin toggle rollback/prompt refresh.

### Product surfaces

- Single-creature Rich CLI Drive UI.
- Textual bare-vs-subcommand dispatch.
- Plain CLI multi-graph and creature-scope behavior.
- Mounted interaction tests for DriveEditor, DriveDetail, DrivesPanel, DrivesTab, and DriveSettingsPanel.
- Stale editor revision and settings conflict overwrite.
- Session/node load races and WebSocket reconnect after unmount.

## Required repair verification sequence

Follow the repository audit loop rather than applying all fixes and running one final smoke test.

1. For each finding, write a regression assertion that fails on the reviewed implementation.
2. Fix the smallest coherent slice.
3. Run the affected unit file(s).
4. Fatten the existing integration workflow for the touched core folder; do not create fragmented integration tests.
5. For API/Studio/Laboratory/multi-node/frontend changes, extend the existing E2E journey functions.
6. Run formatting/lint after each slice.
7. Re-audit for clear, integrity, and behavior bugs.
8. Repeat until no audit finding remains.

## Final ship gates after repair

```bash
pytest tests/unit/ -q
pytest tests/integration/ -q
pytest tests/e2e/test_prog_terrarium.py \
       tests/e2e/test_api_terrarium.py \
       tests/e2e/test_api_studio.py \
       tests/e2e/test_api_settings.py \
       tests/e2e/test_multinode_journey.py \
       tests/e2e/test_multinode_real.py -q
black --check src/ tests/
ruff check src/ tests/
pytest tests/unit/test_file_sizes.py -q
# run the repository dependency-graph and real-config-pollution gates
cd src/kohakuterrarium-frontend
npm run test -- --run
npm run format:check
npm run build
```

Also run dedicated security negative tests with L4 disabled, optional, and required, and with two Laboratory workers capable of attempting direct APP peer traffic.

## Definition of done for round 1

- Every retained finding has a fail-first regression test.
- All Critical and High findings are fixed; none may be reclassified as “follow-up” without explicit maintainer approval.
- Medium findings are fixed or explicitly accepted by the maintainer with corrected docs/UX.
- `implementation-notes.md` is updated to remove superseded completion claims and record the repair results.
- Full verification output is captured from the same final working tree that will be committed.
