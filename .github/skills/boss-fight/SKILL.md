---
name: boss-fight
description: "Practice one orders-service design milestone and test a change or failure (1.6, 2.6, 3.7, 4.6)."
disable-model-invocation: true
---
Use the requested milestone in [ROADMAP.md](../../../ROADMAP.md), the saved state in [PROGRESS.md](../../../PROGRESS.md), and the teaching and handoff rules in [AGENTS.md](../../../AGENTS.md). Use the same orders service from the previous milestone. If it has not been built yet, explain the baseline needed for this milestone without marking earlier lessons complete.

1. **Baseline:** State what the service must promise and the workload or failure under study. Ask for the simplest design and how the learner would test it. Save the pending question and wait.
2. **Changed condition:** Give feedback, then change one relevant condition (such as a restart, repeat request, burst, or dropped reply). Ask for a prediction or revision before running the test. Save where to resume and wait.
3. **Evidence:** Run a focused Python test or simulation with the workspace virtual environment. Compare like with like and report what happened, even if the change did not help. Record the design, trade-off, and test result. Complete the checkpoint only after the learner can explain the result and connect it to the required promise.
