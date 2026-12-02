# Distributed Systems Internals

Start with the same orders service. A caller can retry an order already saved in [Level 2](../02-Storage-Engines-And-Databases/2.6-sqlite-orders-capstone.md), and [Level 3](../03-Distributed-Building-Blocks/3.7-orders-service-capstone.md) showed that a copy can get old. This level asks what changes when the order register lives on several machines that do not always agree or answer.

## Run the Labs

From the repository root in PowerShell, use the existing `.venv`. On a fresh checkout with Python 3.14 and the Windows `py` launcher installed:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install rich
```

Rich is the only extra dependency for Level 4. SQLite comes with Python. The labs use small models or temporary files; no Docker, database server, or distributed cluster is needed.

```powershell
.\.venv\Scripts\python.exe .\04-Distributed-Systems-Internals\labs\order_state_and_majorities.py
```

## Lesson Path

Make one prediction before each lab. When a result surprises you, name what the caller saw and what the system actually stored before moving on. Optional sections add depth, but they are not prerequisites.

| Lesson | The question to answer | Lab |
| :--- | :--- | :--- |
| [4.0 State, Retries, and Majorities](4.0-state-retries-and-majorities.md) | Does this request add a row, and which groups must share a member? | [Order state and groups](labs/order_state_and_majorities.py) |
| [4.1 Partial Failures and Lost Replies](4.1-partial-failures.md) | Can a timeout tell us whether the order exists? | [Request and reply traces](labs/order_request_failures.py) |
| [4.2 Time, Clocks, and Ordering](4.2-time-clocks-and-ordering.md) | Did one event cause another, or do the clocks only make it look that way? | [Logical clocks](labs/vector_clocks_causality.py) |
| [4.3 Partitions, Quorums, and Consistency](4.3-partitions-quorums-and-consistency.md) | Why can a read go backward even though two groups overlap? | [Quorum read trace](labs/quorum_reads.py) |
| [4.4 Elections and Fencing](4.4-elections-and-fencing.md) | What makes an election unique, and what stops an old writer? | [Votes and tokens](labs/raft_election_and_fencing.py) |
| [4.5 Distributed Transactions, Sagas, and Outbox](4.5-distributed-transactions-and-outbox.md) | How can a stopped workflow find its next step without repeating a charge? | [Outbox and replay](labs/saga_orchestrator_outbox.py) |
| [4.6 Partitioned Orders Capstone](4.6-partitioned-orders-capstone.md) | After the split and a lost reply, which requests succeed without creating a duplicate? | [Partitioned orders](labs/partitioned_orders.py) |

Use the [progress log](../PROGRESS.md) to resume a mentorship session and the [roadmap](../ROADMAP.md) to continue with Level 5.