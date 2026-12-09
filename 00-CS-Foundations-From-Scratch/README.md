# Computer Science Foundations From Scratch

Follow one shop order through five small experiments. By the end, you can explain how a request gets from bytes to a lookup result, and where it can spend time waiting. You do not need to build a service or install a database for this level.

Start at [0.1, How a Computer Actually Runs Code](0.1-how-a-computer-runs-code.md), or use the [progress log](../PROGRESS.md) to resume a lesson you've started.

## Run The Labs

Use PowerShell from the repository root, the folder containing [ROADMAP.md](../ROADMAP.md). If the workspace's `.venv` already has Rich, skip to the first lab. If `.venv` is missing, create it using Python 3.14 and the Windows `py` launcher:

```powershell
py -3.14 -m venv .venv
```

If Rich is missing from `.venv`, install it there. It's the only third-party package these labs need:

```powershell
.\.venv\Scripts\python.exe -m pip install rich
```

Run the first lab with:

```powershell
.\.venv\Scripts\python.exe .\00-CS-Foundations-From-Scratch\labs\memory_and_bytes.py
```

## Lesson Path

For each lesson, predict the result before running its lab. Afterward, explain what happened and which assumption made the result possible.

| Lesson | What you will be able to explain | Lab |
| :--- | :--- | :--- |
| [0.1 How a Computer Actually Runs Code](0.1-how-a-computer-runs-code.md) | Why two readers can get different numbers from the same byte. | [Byte formats](labs/memory_and_bytes.py) |
| [0.2 Operating Systems, Processes, and Threads](0.2-operating-systems-processes-and-threads.md) | Which worker sees a change to an ordinary Python list. | [Worker visibility](labs/processes_vs_threads.py) |
| [0.3 Data Structures and Lookup](0.3-data-structures-and-lookup.md) | When to scan, use sorted IDs, or look up an ID by key. | [Lookup probes](labs/order_lookup.py) |
| [0.4 How Programs Talk](0.4-how-programs-talk.md) | When a stream of bytes contains a complete order. | [Local TCP reads](labs/order_message_framing.py) |
| [0.5 Latency, Throughput, and Percentiles](0.5-latency-throughput-and-percentiles.md) | Why equal completion counts can hide very different waits. | [Queue simulation](labs/order_queue_latency.py) |

## Put It Together: Look Up Order 42

This is a walkthrough of how the pieces fit together, not a sixth lab. Suppose a sender asks the shop for order 42 by sending `ORDER 42\n`, where `\n` marks the end of the line.

1. **Encode the ID (0.1).** In UTF-8 text, `42` uses one byte for each digit. That's different from a single byte that represents the number 42 directly.
2. **Recognize the request (0.4).** The receiver might read `ORDER 42` without its newline. It holds those bytes until the newline arrives, then reads `42` as the numeric ID.
3. **Wait for a worker (0.5).** The complete request joins a line with two orders ahead of it, each still needing 5 ms of work. With one worker, order 42 waits 10 ms before its lookup starts.
4. **Reach the records (0.2).** The worker needs access to the in-memory records. A thread in the process that holds them can use the same object if it is given a reference to it.
5. **Look up the ID (0.3).** If the records are `orders_by_id = {42: "tea"}`, `orders_by_id[42]` finds `"tea"` by key, not by position. With 5 ms to handle the request, it finishes 15 ms after joining the line, not counting time on the connection.

## Before Level 1: Diagnose a Stuck Lookup

**Five-minute self-check after 0.5 (no code).** A client asks for order `57` on an open connection and gets no reply. It's the only request on that connection. Assume one of two things is happening:

- The receiver has some of the request bytes but is still waiting for the end of the line.
- The complete request joined the queue, but the worker hasn't started it.

Pick one observation you'd make at the receiver and one at the queue while the lookup is stuck. For each explanation, predict what both observations would show and use them to identify where the request is waiting.

Then continue with [1.0, CPU Cache, Memory, and I/O Primer](../01-OS-And-Networking-Foundations/1.0-cache-and-io-primer.md).