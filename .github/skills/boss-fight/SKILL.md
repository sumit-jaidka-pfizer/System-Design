---
name: boss-fight
description: "Practice one orders-service design milestone and test a change or failure (1.6, 2.6, 3.7, 4.6, or a named track's capstone)."
disable-model-invocation: true
---
Use the requested milestone in [ROADMAP.md](../../../ROADMAP.md), the saved state in [PROGRESS.md](../../../PROGRESS.md), and the teaching and handoff rules in [AGENTS.md](../../../AGENTS.md). For a separate track's capstone, such as Async Programming Capstone 4, use that track's own `ROADMAP.md`, `PROGRESS.md`, and plan instead. Use the same orders service from the previous milestone. If it has not been built yet, explain the baseline needed for this milestone without marking earlier lessons complete.

1. **Baseline:** State what the service must promise and the workload or failure under study. Ask for the simplest design and how the learner would test it. Save the pending question and wait.
2. **Changed condition:** Give feedback, then change one relevant condition (such as a restart, repeat request, burst, or dropped reply). Ask for a prediction or revision before running the test. Save where to resume and wait.
3. **Evidence:** Run a focused lab with the [workspace interpreter](../../../README.md#local-environment-setup) for the execution host. Keep the workload and measurement boundaries fixed, and test guarantees separately from speed. Use an optional service only when selected explicitly. Record what the experiment did and did not establish, even if the change did not help. Complete the checkpoint only after the learner can explain the result and connect it to the required promise.
