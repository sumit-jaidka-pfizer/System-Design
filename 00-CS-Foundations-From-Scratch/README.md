# Computer Science Foundations From Scratch

Follow one shop order through five small experiments: represent its ID as bytes, decide which worker can see it, look it up, send it over a connection, and explain why it might wait. You do not need to build a service or install a database for this level.

## Run The Labs

Use PowerShell from the repository root. The workspace uses Python 3.14 in `.venv`. On a fresh checkout with Python 3.14 and the Windows `py` launcher installed, create the environment and install Rich, the only third-party dependency for these five labs:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install rich
```

Skip setup if `.venv` already has Rich. Run the first lab with:

```powershell
.\.venv\Scripts\python.exe .\00-CS-Foundations-From-Scratch\labs\memory_and_bytes.py
```

## Lesson Path

For each lesson, predict the result before running its lab. Afterward, explain what happened and which assumption made the result possible.

| Lesson | What you will be able to explain | Lab |
| :--- | :--- | :--- |
| [0.1 How a Computer Actually Runs Code](0.1-how-a-computer-runs-code.md) | Why two readers can get different numbers from the same byte. | [Byte formats](labs/memory_and_bytes.py) |
| [0.2 Operating Systems, Processes, and Threads](0.2-operating-systems-processes-and-threads.md) | Which worker sees a change to an ordinary Python list. | [Worker visibility](labs/processes_vs_threads.py) |
| [0.3 Data Structures and Lookup](0.3-data-structures-and-lookup.md) | How sorting lets a search skip work and what breaks if the IDs are not sorted. | [Lookup probes](labs/order_lookup.py) |
| [0.4 How Programs Talk](0.4-how-programs-talk.md) | When a stream of bytes contains a complete order. | [Local TCP reads](labs/order_message_framing.py) |
| [0.5 Latency, Throughput, and Percentiles](0.5-latency-throughput-and-percentiles.md) | Why equal completion counts can hide very different waits. | [Queue simulation](labs/order_queue_latency.py) |

Use the [progress log](../PROGRESS.md) to resume a mentorship session. Once you can trace the order across all five lessons, continue with Level 1 in the [curriculum roadmap](../ROADMAP.md).