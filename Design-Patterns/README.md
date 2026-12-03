# Design Patterns: Learn by Changing Code

Learn to recognize a recurring problem in code, choose a design that fits it, and explain what that design costs. We'll use one small shop checkout, then grow it from quoting shipping to fulfilling an order. No object-oriented or web framework knowledge is required to start.

The 25 lessons cover all 23 classic Gang of Four patterns, a composition primer, and a checkout refactoring capstone. The core path teaches the patterns used along the checkout flow. The optional lessons are available by name and are not capstone prerequisites.

- [Start here: DP 0.1, Strategy](00-Foundations/0.1-strategy-and-changing-rules.md)
- [Roadmap](ROADMAP.md): Core lessons, capstone, and optional classic patterns.
- [Progress](PROGRESS.md): Your current challenge and next action. Ask to **continue Design Patterns** to resume this track rather than the separate [System Design track](../PROGRESS.md).

## How We Learn

Start with the simplest working code. Change one requirement and predict what needs editing. Run both designs on the same inputs, then decide when the extra structure is worth it. Each lesson includes a plain-English primer, a comparison, a lab result, and one unanswered scenario to reason through before moving on.

Run the labs from the System Design workspace root in PowerShell. They use the existing Python environment and Rich; no server or new setup is needed. Each lesson gives the exact command, and each lab checks its own results.

```powershell
.\.venv\Scripts\python.exe .\Design-Patterns\00-Foundations\labs\shipping_strategy.py
```