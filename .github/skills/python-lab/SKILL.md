---
name: python-lab
description: Run or build a contrast-driven system design lab with the core Python environment or an explicitly selected integration.
disable-model-invocation: true
---
Follow [AGENTS.md](../../../AGENTS.md) and use the interpreter from the [setup guide](../../../README.md#local-environment-setup) for the machine running the lab.

1. Reuse an existing lab if it fits. Otherwise put a small runnable comparison in the relevant `labs/` directory. Choose a deterministic model when it can settle the lesson's question. Use files, sockets, or processes when the behavior depends on that boundary.
2. For an explicitly selected real-service integration, check the requirements and explain what it demonstrates that the core lab can't. Don't install anything without approval or swap in a fake without telling the learner. Keep startup, readiness, and cleanup explicit.
3. Ask for a prediction, run the comparison, and show the measured or modeled results side by side. Explain what happened and save one unanswered application question for the learner.
