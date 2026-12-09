# Mac Agent: Verify a Standard Native Python Setup

## What to prove

The [first report](MAC-AGENT-HANDOFF.md#results-fill-this-in-on-the-mac) found that preflight passed, but all five lab commands needed a `PYTHONPATH` override. That run used a manually relocated Python. It did **not** establish why the imports failed or validate the standard setup. Preserve the first report and use the **Round 2 results** below instead.

Start on `macos-validation` at the commit containing this file. Record the commit and check `git status --short --branch`. If there are unrelated edits, stop before switching branches or modifying files. Follow [AGENTS.md](AGENTS.md). Don't install or upgrade anything without explicit approval, alter the old virtual environment, or change lab code to compensate for a broken interpreter.

## 1. Reproduce without installing

From the repository root, in the same Mac Terminal session, run these commands separately. Save each exit code and the first relevant error. If the existing interpreter is missing, mark this reproduction **BLOCKED** rather than rebuilding it here.

```sh
sw_vers -productVersion
.venv/bin/python -m pip --version
.venv/bin/python scripts/check_environment.py --profile core
.venv/bin/python 00-CS-Foundations-From-Scratch/labs/processes_vs_threads.py
```

If preflight passes but the lab fails, inspect the interpreter and paths without changing them:

```sh
.venv/bin/python - <<'PY'
import importlib.util
import os
import platform
import site
import sys

print("Architecture:", platform.machine())
print("Executable:", sys.executable)
print("Prefixes:", sys.prefix, sys.base_prefix)
print("Configured site packages:", site.getsitepackages())
print("Search path:", sys.path)
print("Flags:", sys.flags)
for name in ("rich", "httpx"):
    spec = importlib.util.find_spec(name)
    print(name, spec.origin if spec else "not found")
for name in ("PYTHONHOME", "PYTHONPATH", "__PYVENV_LAUNCHER__"):
    print(name, "set" if name in os.environ else "unset")
PY
```

This probe runs from standard input. If the difference only occurs in script mode, put the same probe temporarily beside both the preflight script and the failing lab, run each directly, then remove only the probes you created. The [script directory can affect imports](https://docs.python.org/3.14/library/sys_path_init.html).

If a variable is inherited, test removing **one at a time** for just the failing command, for example:

```sh
env -u PYTHONHOME .venv/bin/python 00-CS-Foundations-From-Scratch/labs/processes_vs_threads.py
```

Record whether it changes the result. Don't export `PYTHONPATH`, patch `sys.path` in the labs, change shell startup files, or use `-I` as the acceptance test: it removes the script directory that some labs need for sibling imports.

## 2. Verify the documented setup, with approval

Use an existing standard install if available. Otherwise, ask the owner to approve the regular signed [python.org macOS installer](https://docs.python.org/3.14/using/mac.html#installation-steps) and handle any administrator prompt. Choose regular CPython `3.14.x`, not the optional free-threaded build. Use an interpreter that reports `arm64` at runtime; Apple Silicon hardware can still run an Intel interpreter under Rosetta.

Do not alter `/usr/bin/python3`, relocate or re-sign Python, bypass TLS verification, or overwrite `.venv`. If the official installer is unavailable, mark the documented setup **BLOCKED**. A separately approved user-local distribution is a different test; report it as such.

Use a fresh local checkout or a detached worktree at the recorded commit. Keep it on local writable storage, not a network-mounted or cloud-synced directory. From its root, after approval to install the lab packages, follow the [macOS setup](README.md#macos-apple-silicon):

```sh
command -v python3.14
python3.14 -c 'import platform, sys; print(platform.machine(), sys.version, sys.executable)'
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
.venv/bin/python scripts/check_environment.py --profile core
```

Run one step at a time and stop on failure. If `python3.14` resolves to the relocated build or reports `x86_64`, stop before creating the venv. If `pip` reports a certificate or wheel error, preserve the exact error rather than bypassing verification or forcing a source build. Confirm that `pip` and imports resolve inside the new venv.

## 3. Run the unchanged smoke checks

In the fresh environment, run all five [smoke checks](MAC-AGENT-HANDOFF.md#run-the-smoke-checks) exactly as written. No `PYTHONPATH`, no IDE runner, no special launch flags. Run the worker lesson as a script and keep `spawn`; [fork is unsafe on macOS](https://docs.python.org/3.14/library/multiprocessing.html#contexts-and-start-methods). Keep SQLite WAL on local writable storage and the HTTP servers on loopback. Compare the expected counts, replies, and recovery results, not Windows timings. After Terminal passes, check that VS Code selects the same interpreter if the learner uses it there.

If the standard environment passes, don't change the labs. If it fails, record the smallest reproducible failure and distinguish a setup or packaging issue from a repo issue before proposing a fix. No new dependencies, backend, lockfile, CI setup, or lesson changes in this pass.

## Round 2 results

- Tested commit:
- macOS version and running Python architecture:
- Python distribution, Python version, SQLite version:
- Environment: reused for reproduction / fresh for acceptance:
- Command or environment difference that explained the original failure (or **not established**):

| Check | Status | Observed evidence |
| :--- | :--- | :--- |
| First-round import failure reproduced without overrides | Not run | |
| Clean standard macOS setup, `pip check`, and core preflight | Not run | |
| Worker visibility | Not run | |
| SQLite WAL | Not run | |
| SQLite API contract | Not run | |
| Loopback comparison | Not run | |
| Cache capstone | Not run | |

Record **PASS**, **FAIL**, or **BLOCKED**, with the observed exit code and relevant output. An override pass does not count as an acceptance pass. Omit credentials and machine-specific paths. Fill in this section on the validation branch, run `git diff --check`, and leave the changes for the owner to commit and push. Do not push or merge.
