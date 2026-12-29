# Async Programming

> **Status:** Plan approved on 2026-12-16. On 2026-12-29 the learner asked for the remaining lessons to be built ahead of teaching; the [roadmap](ROADMAP.md) links the ones that are prepared, and [Progress](PROGRESS.md) shows where to resume.

This track teaches asynchronous programming from first principles, without assuming a programming language. Small Python labs check each idea as it is taught, mostly as deterministic models. The track then maps the ideas onto Python's `asyncio` and Java.

- [Roadmap](ROADMAP.md) and [Progress](PROGRESS.md): what to learn next and your current challenge. Ask to **continue Async Programming** to resume this track rather than the separate [System Design track](../PROGRESS.md).
- [Curriculum plan](PLAN.md): each lesson's full specification. Its decisions and their reasons are in [Section 18](PLAN.md#18-review-checklist-for-this-plan).
- **Core path:** 26 lessons in three milestones, the Python and Java chapters, 36 practice items, and Capstone 4. Five optional lessons never block it.
- The main System Design lesson [Waiting, Threads, and Async](../01-OS-And-Networking-Foundations/1.2-waiting-threads-and-async.md) remains a short bridge. This track provides the full, deeper treatment.
- Core labs need only Python 3.14 and Rich: the **Starter** profile in the [setup guide](../README.md#local-environment-setup). They need no service or network access. The Java chapter also needs JDK 25, which the Windows WorkSpace already has.

The core path does **not** start with `async/await`. It starts with timelines, waiting, state, scheduling, and the observable difference between doing work in sequence, overlap, and true parallel execution.
