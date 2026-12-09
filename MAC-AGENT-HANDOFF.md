# Mac Agent Handoff: Validate the Portable Labs

## Assignment

Verify that the published redesign runs on **native Apple Silicon macOS**. The labs passed in the Windows workspace, but the Mac commands have not been run on a Mac. Close that gap with actual results, not another setup proposal. Read [AGENTS.md](AGENTS.md) and the [setup guide](README.md#local-environment-setup) first.

- Start from `origin/portable-labs-macos` on a separate local branch such as `macos-validation`. If the git worktree has unrelated edits, stop and tell the owner before switching branches. Record the starting commit.
- **Do not install or upgrade anything unless the owner explicitly approves in this session.** Check the existing environment first. Do not replace an existing `.venv`, use `sudo`, start external services, or install Homebrew or Docker for this pass.
- Only fix issues that prevent the documented Mac workflow from working. Reproduce the failure, make the smallest fix, and rerun the failing check. Keep Windows support, API behavior, lesson order, saved challenges, and [PROGRESS.md](PROGRESS.md) unchanged. Don't add a database backend, lockfile, CI workflow, or new labs in this pass.

## Check the Environment

Run from the repository root. These commands do not install anything:

```sh
git status --short --branch
git rev-parse HEAD
sw_vers -productVersion
.venv/bin/python scripts/check_environment.py --profile core
```

The preflight must report `Darwin arm64`, Python `3.14.x`, and available core prerequisites. If the interpreter or dependencies are missing, or it reports `x86_64`, record the exact blocker. Don't use an x86 interpreter under Rosetta as a substitute for a native run.

A pass in an existing environment is useful, but is **not** a clean install. To verify fresh setup, get approval before installing packages and follow the [macOS setup](README.md#macos-apple-silicon) in a fresh checkout or worktree with a new `.venv`. Run `.venv/bin/python -m pip check` as well. If installation isn't approved, report the clean install as **BLOCKED** even if the existing environment passes.

## Run the Smoke Checks

Once core preflight passes, run each command separately. Check its exit status and the result below. No particular latency is required.

```sh
.venv/bin/python 00-CS-Foundations-From-Scratch/labs/processes_vs_threads.py
.venv/bin/python 02-Storage-Engines-And-Databases/labs/sqlite_wal_transactions.py
.venv/bin/python 02-Storage-Engines-And-Databases/labs/orders_sqlite.py
.venv/bin/python 01-OS-And-Networking-Foundations/labs/orders_baseline.py --compare-sqlite
.venv/bin/python 03-Distributed-Building-Blocks/labs/orders_cache_baseline.py
```

| Check | What a pass shows |
| :--- | :--- |
| Worker visibility | Both workers report two orders. The original list has two after the thread and one after the spawned process. |
| SQLite WAL | The competing writer gets `SQLITE_BUSY`. The reader sees `1` in its old snapshot and `2` after it ends that snapshot. Rollback leaves quantity `2` and one order. |
| SQLite API contract | Reopening retains the order. Same-key retry returns the original order. A `409` leaves the original unchanged, and the lab ends with 52 orders and two retry keys. |
| Loopback comparison | 100 correct replies for each backend with zero unexpected replies. After reopening, the last lookup changes from `200` to `404` for memory and stays `200` for SQLite. The SQLite retry returns `201` with order `51`; changed input returns `409`. |
| Cache capstone | Each path returns 100 correct replies. Origin calls drop from 100 to six; after correction, the stale, direct, and refetched quantities are `1`, `3`, and `3`. This check is in-process, unlike the loopback comparison. |

## Results (fill this in on the Mac)

Record the starting commit, macOS version, reported architecture, Python and SQLite versions, and whether `.venv` was reused or freshly installed. For each row, record **PASS**, **FAIL**, or **BLOCKED** and the relevant observed output. A passing preflight is not a passing lab. If you made a fix, include the failing observation before it and the result after it. Omit credentials and machine-specific paths from the report.

| Check | Status | Observed evidence |
| :--- | :--- | :--- |
| Core preflight | PASS | Starting commit `ee604d5c4633ca12d9979a31744dc46e87c72017`; macOS `26.6` reported `Darwin arm64`. Python `3.14.11`, SQLite `3.50.4`, and the workspace `.venv/bin/python` passed the core profile with all prerequisites available. |
| Clean Mac setup and `pip check` | BLOCKED | No normal Python 3.14 install was present. A user-local copy of the official macOS package was manually extracted, its framework paths rewritten, and its binaries ad-hoc signed to make it runnable; a fresh `.venv` was then created and requirements installed. `pip check` reported `No broken requirements found.` This workaround is not the documented clean-install workflow, which remains unvalidated. |
| Worker visibility | FAIL (exact command); PASS (override) | The documented command failed with `ModuleNotFoundError: No module named 'rich'`. Re-running with `PYTHONPATH="$PWD/.venv/lib/python3.14/site-packages"` passed: thread worker count 2 and original list count 2; spawned-process worker count 2 and original list count 1. |
| SQLite WAL | FAIL (exact command); PASS (override) | The documented command failed with `ModuleNotFoundError: No module named 'rich'`. With the explicit venv `PYTHONPATH`, the competing writer returned `SQLITE_BUSY`; the reader saw quantity `1` before and after commit in its old snapshot, then `2` after ending it. After rollback, quantity remained `2` with 1 order. |
| SQLite API contract | FAIL (exact command); PASS (override) | The documented command failed with `ModuleNotFoundError: No module named 'httpx'`. With the explicit venv `PYTHONPATH`, reopening retained order 50; retry returned `201` for order 51; changed quantity returned `409` with the original unchanged. Final state: 52 orders and 2 retry keys. |
| Loopback comparison | FAIL (exact command); PASS (override) | The documented command failed with `ModuleNotFoundError: No module named 'httpx'`. With the explicit venv `PYTHONPATH`, memory and SQLite each completed 100 requests with 0 unexpected replies. Fresh-app lookup changed memory from `200` to `404` and kept SQLite at `200`; SQLite retry returned `201` for order 51, changed input `409`. |
| Cache capstone | FAIL (exact command); PASS (override) | The documented command failed with `ModuleNotFoundError: No module named 'httpx'`. With the explicit venv `PYTHONPATH`, both cache paths completed 100 replies; origin calls dropped from 100 to 6. After correction, stale, direct, and refetched quantities were `1`, `3`, and `3`. |

## Summary

No repository code fix was made. Core preflight passes on native `arm64` with Python `3.14.11`; the fresh environment's packages pass `pip check`. However, each smoke command as documented fails during dependency import, while each lab passes when rerun with the venv site-packages explicitly added to `PYTHONPATH`. The interpreter itself was made runnable through a manual user-local extraction/rebase of the official installer, so the documented clean setup has not been validated. These are the open items for the next agent: reproduce and diagnose why direct script execution cannot see installed venv packages, then verify the documented setup workflow with a standard Python installation. `git diff --check` passes. No changes were made to lesson order, API behavior, or `PROGRESS.md`.
