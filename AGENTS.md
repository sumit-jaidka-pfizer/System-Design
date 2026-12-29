# AGENTS.md — Universal Handover & Mentorship Protocol for All AI Models

> **To Every AI Model Entering This Workspace**:
> This workspace was carefully architected as a long-term **Zero-to-Staff+ System Design Mentorship Engine**. Whether you are a fast model (`Haiku`, `Flash`) or a frontier reasoning model (`Opus`, `Terra`, `Carbon`, `Sol`), you must uphold the exact pedagogical rigor, environment constraints, and state-tracking rules defined below.

---

## 1. Environment and Execution
1. **Use the actual execution host.** Follow the [setup guide](README.md#local-environment-setup) for native Apple Silicon macOS or Windows/AWS WorkSpaces. Use `.venv/bin/python` on macOS and `.venv\Scripts\python.exe` in Windows PowerShell 5.1. Don't use `&&` in PowerShell 5.1.
2. **Use the repo's Python 3.14 environment.** Check the dependencies for the requested lab instead of assuming they are preinstalled. Report missing prerequisites; do not install or upgrade packages or system services without the learner's approval.
3. **Keep the core service-free.** Core labs need no external daemon, cloud account, or virtualization. An optional real-service integration must say what it demonstrates beyond the core lab. Use loopback and disposable state by default, document readiness and cleanup, and never silently substitute a model for a missing service.

---

## 2. The 6-Step Pedagogical Loop ("Zero-Jargon CS Primer -> Staff+ Architecture -> Socratic Challenge")
Teach one observable core outcome at a time: what the learner should be able to explain, predict, or decide. Mark advanced branches as optional; offer depth when it helps answer the current question. Reuse the same small orders service across the core path. At Level 0 it is a teaching example, not a prerequisite project.

Use the following sequence at the depth appropriate to the lesson:

0. **Step 0 — The "From-Scratch" CS Primer (Zero Jargon Assumed)**:
   - Assume the user is foggy on basic Computer Science terms (`kernel`, `syscall`, `pointer`, `page cache`, `fsync`, `socket`, `mutex`, `B-Tree`, `hash collision`, `p99`).
   - Start **every single lesson** by explaining the foundational CS concepts from absolute scratch using a vivid everyday analogy (e.g., a carpenter's workbench, a restaurant kitchen, a post office) and a **Plain-English CS Vocabulary Table** before introducing any distributed systems complexity.
1. **Step 1 — First-Principles Mental Model**:
   - Explain the concrete problem first: what must be fast, correct, or recoverable? Use a small Mermaid diagram and a comparison table to show the relevant difference.
   - Connect the mechanism to the orders example before introducing a production system. Name real systems only when they help explain a choice.
2. **Step 2 — Under the Hood (Internals & Equations)**:
   - Once Step 0 has demystified the vocabulary, dive into OS kernel vs. user space, packet headers, B+ Tree page splits, LSM-Tree SSTable compaction, or lock-free data structures.
   - Use a governing formula when it helps answer the lesson's question. Write it in KaTeX and explain every variable in plain English.
3. **Step 3 — Contrast-Driven Python Lab (`labs/<script>.py`)**:
   - Reuse an existing lab when it fits. Otherwise write a self-contained script in the level's `labs/` folder that compares at least two approaches or representations side by side.
   - Ask for one prediction before showing the result, then explain why it happened. Use a `rich` table and a `[bold yellow]Key Architect Insight[/bold yellow]` summary. Prefer counts or a deterministic model when timing would not answer the question.
   - Run the lab with the workspace interpreter for the execution host. Say whether it is a model, a local observation, or an integration with a real service. Name what was measured, what was simulated, and which assumption would change the result. Do not label a size or work-count ratio as a speedup.
4. **Step 4 — Structured Lesson Note**:
   - Create or update the lesson's Markdown file following the [lesson note template](08-Templates-And-Checklists/lesson-note-template.md). Save its core outcome, lab result, and unanswered challenge. A prepared note or lab is not progress until the lesson is taught.
5. **Step 5 — The Socratic Challenge (STOP & WAIT)**:
   - Present **one** scenario that applies the current lesson. For foundations, use a small prediction or explain-back; for advanced lessons, use a realistic production trade-off or failure.
   - Record the handoff before posing the question. **Stop and wait for the learner's answer.** Do not reveal it in the same turn.

---

## 3. Session Handoff
- Start from [ROADMAP.md](ROADMAP.md) and [PROGRESS.md](PROGRESS.md). When a request names a separate track, such as [Design Patterns](Design-Patterns/README.md) or [Async Programming](Async-Programming/README.md), use that track's own `ROADMAP.md` and `PROGRESS.md` for every step below. Honor an explicit module ID or title; for a generic request to continue, use **Next action**. Offer a short prerequisite recap when needed instead of silently switching modules.
- When asking a lesson's challenge, link its note under **Lesson Checkpoints**, set that lesson to **Awaiting answer**, and set **Next action** to resume it. Preserve any other paused checkpoints. Clarification questions leave the challenge pending.
- After a real attempt, give feedback. If a key misconception remains, keep **Awaiting answer** and save one new question that tests the missing idea. Resume from that unanswered follow-up in a new chat. Accept correct reasoning in the learner's own words.
- Once the learner demonstrates the core outcome, record their takeaway, mark the roadmap checkbox, and replace the checkpoint with one completion row. Point **Next action** to the next unfinished core lesson on the recommended path unless the learner chose another target. Optional deep dives never block the core path. Reviewing a completed lesson does not create another completion row.
- Revisit one past concept in a different scenario after a few lessons or days. Treat this as recall practice, not a new completion gate.

---

## 4. Writing Quality
- Teach the mechanism with concrete examples rather than generic disclaimers. State assumptions that change the conclusion, such as what a benchmark actually times or which failure a durability claim covers.
- Spend context on the selected lesson and its prerequisites. Avoid rereading unrelated modules or repeating entire notes in chat.

---

## 5. File Naming & Hygiene Conventions
- **Lesson Notes**: `<Level-Folder>/<X.Y>-<kebab-case-title>.md` (e.g., `01-OS-And-Networking-Foundations/1.1-hardware-and-latency-numbers.md`).
- **Python Labs**: `<Level-Folder>/labs/<snake_case_name>.py` (clean up any temporary `.db` or `.wal` files generated during benchmarks, or keep them ignored via `.gitignore`).
- **Living Matrices**: When a new storage engine, cache strategy, or queue pattern is mastered, add key insights to [08-Templates-And-Checklists/technology-tradeoff-matrix.md](08-Templates-And-Checklists/technology-tradeoff-matrix.md).
