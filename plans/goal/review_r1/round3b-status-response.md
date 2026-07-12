# Round-3c repair — response to `round3b-status.md`

> **Reviewed:** all six defects reproduced in
> [`round3b-status.md`](./round3b-status.md) (SHA-256
> `4d7c5b10e033b6bcc89e5c83c37b627b9cdb63278e989f812ffdd6ee573c9ff4`), plus the
> documentation and Git-state notes.
>
> **Result:** all six are fixed, each with a fail-first regression encoding the
> reviewer's exact reproduction (confirmed failing on the pre-fix code, passing
> after). Per-finding record in [`fix-report.md`](./fix-report.md) §4d, and the
> §4c overstatements the reviewer flagged are corrected in place. Nothing
> committed. The reviewer's finding that these were real is accepted without
> dispute — the round-3b lock fix in particular under-delivered by *disclosing*
> the nanogap rather than closing it.

## Release blockers

| # | Defect | Fix | Fail-first regression |
|---|--------|-----|----------------------|
| 1 | R1-14 migration lock still ownership-racy (unlink after final stat; age/owner race deletes an unstamped replacement) | The pathname / token / stale-takeover-by-unlink scheme is **deleted** and replaced with `utils/file_lock.py` `FileLock` — an OS-level exclusive lock (fcntl.flock / msvcrt.locking) held via an open handle for the **full migration lifetime**, kernel-released on process death, never unlinked (`drive/store_migration.py`, 510→344 lines) | `TestMigrationLockOwnership` replaced with OS-lock invariants: mutual exclusion, no foreign deletion, release-does-not-unlink, reacquire-after-free, and OS auto-release on holder death via a subprocess kill. Both reproduced probes no longer reproduce |
| 2 | Temporarily deferred uncertain recovery loses recovery semantics | The uncertain-supersede is done ONLY inside the atomic mutation that admits the recovery delivery; a deferred recovery leaves the uncertain row intact so the next reconcile recovers it with `RECOVERY_WARNING` (`drive/manager_reconcile.py`) | The bug-encoding readiness-gated test corrected to assert retention; `test_deferred_recovery_retains_uncertain_then_recovers_when_cleared` proves defer→retain→clear→`drive_recovery`, no `resume` |
| 3 | Duplicate-home fan-out leaves a trusted route | `fanout_list_views` restructured to collect-all → validate → warm; a duplicate-home Drive raises `DriveRouteIntegrityError` and is **never cached** (fails closed) (`drive/multi_node.py`) | `test_duplicate_home_fanout_leaves_no_trusted_route`: raise + both caches stay `None` + next write re-probes/refuses (`calls == []`) |

## Additional defects

| # | Defect | Fix | Fail-first regression |
|---|--------|-----|----------------------|
| 4 | Memory repository commit not atomic | `commit` snapshots the nine canonical containers before the apply loop and restores them on any exception; shallow copy suffices because `_apply` replaces records via `dataclasses.replace` (R1-07 isolation preserved) (`drive/memory.py`) | `test_mid_commit_failure_restores_full_precommit_state` fails the **last** `_apply` step and asserts the full pre-commit state (no `PARTIALLY-COMMITTED`) |
| 5 | Saved viewer still mutates the parent session | `_read_saved_drives` no longer constructs a `SessionStore`; it derives the sidecar path directly and opens it via a new path-based `open_drive_repository_readonly` (`drive/store.py`, `api/routes/persistence/saved_drives.py`) | `test_viewing_driveless_session_does_not_initialise_parent`: parent `.kohakutr` byte-size unchanged (pre-fix 0→106496) |
| 6 | `EINVAL` dir-fsync treated as success | `_fsync_dir_fd` logs WARNING + returns `False` on `EINVAL`; `_atomic_write` returns whether the directory barrier held; docstring states file-content durability is strict, directory-entry durability best-effort where the platform rejects it (`studio/identity/drive_settings_io.py`) | `test_dir_fsync_einval_is_tolerated_but_signalled`: asserts the WARNING + `False` signal, not silent success |

## On the "OS-backed lock" requirement (blocker 1)

The reviewer's demand — "an OS-backed lock held for the full migration lifetime"
— is met exactly. The lock is now held via an open file handle for the entire
migration; the kernel releases it if the holder dies mid-migration; there is no
unlink anywhere in the acquire/hold/release path, so both round-3b races (the
final-stat→unlink window and the age/owner-read window) are eliminated by
construction rather than narrowed. The disclosed nanogap is gone with the
pathname-unlink scheme that produced it.

## Ship-gate

| Gate | Result |
|---|---|
| `pytest tests/unit/` + `tests/integration/` (combined) | **12,891 passed, 12 skipped** |
| `pytest tests/e2e/` required-6 (prog_terrarium, api_terrarium, api_studio, api_settings, multinode_journey, multinode_real) | **50 passed** |
| `black --check` / `ruff check` (src + tests) | clean (1,386 files) |
| Frontend | unchanged this round (all six fixes are backend); vitest 788 / build green stand from round-3 |

Every fix landed in a distinct source file — no two fixers touched the same
module — and the combined suite confirms they compose.

## On the documentation and Git-state notes

The reviewer's corrections are accepted and applied:

- **`fix-report.md` §4c overstatements** — a correction note now heads §4c
  flagging the four premature claims (lock, fan-out R1-16, saved-viewer
  read-only, dir-fsync) plus the recovery gap, each pointing to §4d where it is
  properly closed.
- **`implementation-notes.md` "three repair passes"** — corrected to five
  (heading and the recording sentence), now referencing §4b/§4c/§4d and the
  round-3/round-3b responses.
- **Empty index / working-tree state** — unchanged and not claimed otherwise;
  the work remains an unstaged working tree for the maintainer to review and
  stage.
- **`plans/` is `.gitignore`d** — these reports will not ship unless
  force-added or the ignore policy changes; noted, not altered.
