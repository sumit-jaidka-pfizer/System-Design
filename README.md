# System Design Mastery: Zero to Staff+ & AI-Native Architect (2026+)

An interactive, Socratic, **Python-lab-driven** System Design workspace engineered for **FAANG/Staff+ Interviews**, **Real-World Production Architecture**, **Deep Distributed Systems Internals**, and **Modern AI-Native System Design**.

---

## Quick Start (How to Use This Workspace in VS Code)

1. **Start from scratch:** In Copilot Chat, run `/learn-topic 0.1` to learn what happens when a computer runs code. Follow the [roadmap](ROADMAP.md) from there.
2. **Answer the challenge:** Each lesson starts with basic terms, shows a concrete example and a lab, and ends with one question. Reply before moving to the next lesson.
3. **Resume in any chat:** Use `/learn-topic continue` to follow **Next action** in [PROGRESS.md](PROGRESS.md), or give a lesson number to switch topics. If slash commands are unavailable, ask in plain English: "Start lesson 0.1 using the workspace learning workflow."

For labs, choose the [macOS or Windows setup](#local-environment-setup) for the machine that will run them.

Other commands: `/python-lab <topic>` for a local lab, `/review-drill` for recall practice, `/boss-fight 1.6` for the first capstone, and `/mock-interview <topic>` for interview practice.

---

## Model Choice

Start with Auto or a fast model for lessons and lab walkthroughs. Switch to a stronger reasoning model for a difficult proof, a capstone with competing constraints, or a second opinion on a mock interview. Judge the result by whether you can explain the mechanism and predict what changes, not by the model's name or context window. Refer to the current module rather than attaching the whole workspace.

---

## Workspace Architecture

| Path | Purpose |
| :--- | :--- |
| [ROADMAP.md](ROADMAP.md) | Curriculum from computer science basics to AI-native system design |
| [PROGRESS.md](PROGRESS.md) | Next action, paused lessons, and completed challenges |
| [AGENTS.md](AGENTS.md) | Universal handover instructions & quality bar for all AI models in this workspace |
| [.github/copilot-instructions.md](.github/copilot-instructions.md) | Workspace-wide Copilot entry point |
| [learn-topic skill](.github/skills/learn-topic/SKILL.md) | Shared workflow for starting and resuming lessons |
| `00` through `04` folders | Prepared core lessons and runnable local labs |
| `05` through `07` folders | Planned production, case study, and AI systems lessons in the [roadmap](ROADMAP.md) |
| [Design Patterns](Design-Patterns/README.md) | Separate local Python track; no service dependencies |
| [Async Programming](Async-Programming/README.md) | Separate track: language-neutral async foundations, Python labs, and a Java chapter; no service dependencies |
| [08-Templates-And-Checklists/](08-Templates-And-Checklists/) | Interview framework, 2026 latency numbers, trade-off matrices, lesson note template, and mock interview scorecards |

---

## Local Environment Setup

Use CPython 3.14 for a new environment. Run the commands from the repository root. Create `.venv` on each machine; don't copy it between Windows and macOS. If your existing environment passes the preflight for the lab you want to run, don't reinstall its packages.

### macOS (Apple Silicon)

Use a native Python 3.14 interpreter (for example, from the [Python macOS downloads](https://www.python.org/downloads/macos/)). In Terminal, run:

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/check_environment.py
```

On Apple Silicon the check should report `Darwin arm64`. If it reports `x86_64`, use a native terminal and interpreter and create the environment again on the Mac.

### Windows (PowerShell 5.1)

Reuse the WorkSpaces `.venv` if it already has the packages. On a fresh Windows clone with Python 3.14 and the `py` launcher, run:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe .\scripts\check_environment.py
```

### Choose the packages you need

| Profile | Install in `.venv` | Preflight argument |
| :--- | :--- | :--- |
| **Starter**: Level 0, Level 4, Design Patterns, or Async Programming | `-m pip install rich` | `--profile starter` |
| **Core**: all prepared core labs | `-m pip install -r requirements.txt` | `--profile core` (default) |
| **Analytics**: optional Level 2 SQLite/DuckDB comparison | `-m pip install rich duckdb` | `--profile analytics` |

Run the package command with the `.venv` interpreter for your OS. Pass the profile argument to [check_environment.py](scripts/check_environment.py) to see which interpreter and imports are available. The check does not install anything or start a server. In VS Code, use **Python: Select Interpreter** if the editor has already selected a different environment.

### Run the labs on either host

Most lesson notes show the Windows command. On macOS use `.venv/bin/python` and replace backslashes in the lab path with `/`. For example:

```sh
.venv/bin/python 00-CS-Foundations-From-Scratch/labs/memory_and_bytes.py
```

Use the interpreter for the machine actually running the lab, even if you later plan to repeat it on another host. Benchmark timings from one machine aren't expectations for the other.

## Core Labs and Optional Integrations

The core path needs no database server, broker, cloud account, or virtualization. Keep deterministic models for experiments that need a repeatable trace, and use real files or sockets when the outcome depends on them. Optional integrations are not completion gates.

Start the optional integration work with [Measure Before Scaling](02-Storage-Engines-And-Databases/README.md#optional-measure-before-scaling). One command compares the original in-memory app and the SQLite app with the same HTTP client over loopback and checks reopening separately. It uses a temporary database and doesn't install or require a database daemon. Future comparisons with native services should each specify the dependency, start/readiness and stop steps, and a check the local model cannot perform.
