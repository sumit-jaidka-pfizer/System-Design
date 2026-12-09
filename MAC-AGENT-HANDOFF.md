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
| Core preflight | Not run | |
| Clean Mac setup and `pip check` | Not run | |
| Worker visibility | Not run | |
| SQLite WAL | Not run | |
| SQLite API contract | Not run | |
| Loopback comparison | Not run | |
| Cache capstone | Not run | |

Summarize any changes and open blockers. Run `git diff --check` and leave the report and any fixes on the validation branch. **Do not push or merge.** The owner will push the branch for review.
