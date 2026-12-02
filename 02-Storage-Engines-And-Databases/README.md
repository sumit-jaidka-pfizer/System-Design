# Storage Engines and Databases

In the [Level 1 capstone](../01-OS-And-Networking-Foundations/1.6-orders-service-capstone.md), a fresh app lost its in-memory orders. Start with that problem: how do we keep an order, look it up, and avoid creating it twice when a reply goes missing? Each lesson reuses the same three fields: order ID, item, and quantity.

## Run the Labs

Run the commands from the repository root in PowerShell. Use your existing `.venv` if it is set up. On a fresh checkout with Python 3.14 and the Windows `py` launcher installed:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install rich fastapi httpx uvicorn
```

SQLite comes with Python; you do not need a database server or Docker. Install DuckDB only to run the optional analytics lab:

```powershell
.\.venv\Scripts\python.exe -m pip install duckdb
```

Start with the three fields in the table lesson:

```powershell
.\.venv\Scripts\python.exe .\02-Storage-Engines-And-Databases\labs\orders_tables.py
```

## Core Path

Before each lab, make one prediction. Then explain the result using the example from the lesson. You can follow this path without taking either deep dive.

| Lesson | The question to answer | Lab |
| :--- | :--- | :--- |
| [2.0 Tables, Queries, and Keys](2.0-tables-queries-and-keys.md) | Which rule rejects a bad row, and which structure helps find a good one? | [Scan vs. index](labs/orders_tables.py) |
| [2.2 Transactions and Isolation](2.2-transactions-and-isolation.md) | When can a change be seen, and what does rollback discard? | [Two SQLite connections](labs/sqlite_wal_transactions.py) |
| [2.3 Replication and Stale Reads](2.3-replication-and-stale-reads.md) | How can a committed order still be missing from a read or a reply? | [Delayed follower model](labs/replica_lag.py) |
| [2.4 Sharding and Hot Keys](2.4-sharding-and-hot-keys.md) | Which shard gets a request, and why might one be much busier? | [Request placement model](labs/order_sharding.py) |
| [2.6 SQLite Orders Capstone](2.6-sqlite-orders-capstone.md) | Which two records let an order survive reopening the file and a retry find it again? | [File-backed orders API](labs/orders_sqlite.py) |

## Optional After 2.2

| Lesson | Take it when you want to understand | Lab |
| :--- | :--- | :--- |
| [2.1 Pages, Logs, and Sorted Runs](2.1-pages-logs-and-sorted-runs.md) | Why doing less write work now can mean more reading or merging later. | [Modeled data writes](labs/page_updates_vs_runs.py) |
| [2.5 Orders and Analytics](2.5-orders-and-analytics.md) | Why finding one order and producing a report are different jobs. | [SQLite and DuckDB queries](labs/orders_analytics.py) |

Use the [progress log](../PROGRESS.md) to resume a mentorship session and the [curriculum roadmap](../ROADMAP.md) to continue with Level 3.