# System Design Mastery: Zero to Staff+ & AI-Native Architect (2026+)

An interactive, Socratic, **Python-lab-driven** System Design workspace engineered for **FAANG/Staff+ Interviews**, **Real-World Production Architecture**, **Deep Distributed Systems Internals**, and **Modern AI-Native System Design**.

---

## Quick Start (How to Use This Workspace in VS Code)

1. **Start from scratch:** In Copilot Chat, run `/learn-topic 0.1` to learn what happens when a computer runs code. Follow the [roadmap](ROADMAP.md) from there.
2. **Answer the challenge:** Each lesson starts with basic terms, shows a concrete example and a lab, and ends with one question. Reply before moving to the next lesson.
3. **Resume in any chat:** Use `/learn-topic continue` to follow **Next action** in [PROGRESS.md](PROGRESS.md), or give a lesson number to switch topics. If slash commands are unavailable, ask in plain English: "Start lesson 0.1 using the workspace learning workflow."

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
| `00` through `07` folders | Lesson notes and runnable Python labs (no Docker required) |
| [08-Templates-And-Checklists/](08-Templates-And-Checklists/) | Interview framework, 2026 latency numbers, trade-off matrices, lesson note template, and mock interview scorecards |

---

## Local Environment Setup (If Cloned on a New Machine)

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```
