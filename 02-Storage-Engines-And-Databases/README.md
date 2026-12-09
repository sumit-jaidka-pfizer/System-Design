# Storage Engines and Databases

In the [Level 1 capstone](../01-OS-And-Networking-Foundations/1.6-orders-service-capstone.md), a fresh app lost its in-memory orders. Here you'll use a SQLite file to keep those records and give clients a safe way to retry a create. Along the way, separate three questions: what has been saved, what a reader can see, and what the client knows.

Start at [2.0, Tables, Queries, and Keys](2.0-tables-queries-and-keys.md), or use the [progress log](../PROGRESS.md) to resume a lesson you've started.

## Run the Labs

Use the [core setup](../README.md#local-environment-setup) from the repository root. SQLite comes with Python; you don't need a database server. Use the analytics profile only for the optional DuckDB comparison.

Start with the table lesson on macOS:

```sh
.venv/bin/python 02-Storage-Engines-And-Databases/labs/orders_tables.py
```

Or on Windows:

```powershell
.\.venv\Scripts\python.exe .\02-Storage-Engines-And-Databases\labs\orders_tables.py
```

## Core Path

Before each lab, make one prediction. Then explain the result using the example from the lesson. You can follow this path without taking either deep dive.

| Lesson | The question to answer | Lab |
| :--- | :--- | :--- |
| [2.0 Tables, Queries, and Keys](2.0-tables-queries-and-keys.md) | Which rule rejects a bad row, and which structure helps find a good one? | [Scan vs. index in SQLite](labs/orders_tables.py) |
| [2.2 Transactions and Isolation](2.2-transactions-and-isolation.md) | When can a change be seen, and what does rollback discard? | [Two connections to one SQLite file](labs/sqlite_wal_transactions.py) |
| [2.3 Replication and Stale Reads](2.3-replication-and-stale-reads.md) | How can a committed order still be missing from a read or a reply? | [Delayed follower model](labs/replica_lag.py) |
| [2.4 Sharding and Hot Keys](2.4-sharding-and-hot-keys.md) | Which shard gets a request, and why might one be much busier? | [Request placement model](labs/order_sharding.py) |
| [2.6 SQLite Orders Capstone](2.6-sqlite-orders-capstone.md) | Which two records let an order survive reopening the file and a retry find it again? | [Real SQLite file, in-process API calls](labs/orders_sqlite.py) |

## Optional After 2.2

| Lesson | Take it when you want to understand | Lab |
| :--- | :--- | :--- |
| [2.1 Pages, Logs, and Sorted Runs](2.1-pages-logs-and-sorted-runs.md) | Why doing less write work now can mean more reading or merging later. | [Modeled data writes](labs/page_updates_vs_runs.py) |
| [2.5 Orders and Analytics](2.5-orders-and-analytics.md) | Why finding one order and producing a report are different jobs. | [SQLite and DuckDB queries](labs/orders_analytics.py) |

## Put It Together: One Create, One Committed Order

In the capstone, a client sends `POST /orders` with `{"item":"pencil","quantity":2}` and `Idempotency-Key: checkout-51`. The client chooses the key before sending. The lab already has orders numbered `1` through `50`, so SQLite assigns ID `51` in this run; the client doesn't need to guess that ID.

1. **Store two facts together (2.0, 2.2).** One row holds order `51`. Another maps `checkout-51` to that order. The app commits both before returning `201`.
2. **Separate commit from reply (2.3).** A client that times out can't tell from the timeout alone whether the database committed. It can reuse its original request key even if it never learned the order ID.
3. **Reopen and repeat (2.6).** A fresh app opens the same SQLite file. Repeating the keyed create with the same input returns order `51` without adding a row. Using the key with quantity `3` returns `409` and leaves the order unchanged.

The capstone deliberately repeats a request; it doesn't actually drop a reply. The replication and sharding labs model copies and routing, while the capstone uses one SQLite database. They do not measure the capacity of a replicated or sharded service.

## Before Level 3: Keep the SQLite Baseline

Keep the lookup and retry results after reopening the file. Also keep the `SCAN` and indexed `SEARCH` plans for the same item query, along with the unchanged query result. Those are checks of correctness and how the database finds rows, not request timings.

Start with [3.0, Routing, Queues, and Pub/Sub](../03-Distributed-Building-Blocks/3.0-routing-queues-and-pub-sub.md). Before changing the service to address a slow read or a burst, measure that workload against the SQLite version and keep its response and retry checks intact.

### Optional: Measure Before Scaling

Run the [shared loopback benchmark](../01-OS-And-Networking-Foundations/labs/orders_baseline.py) from the repository root. It starts and stops each app for you, picks free loopback ports, and removes the temporary SQLite file at the end. No separate server terminal is needed.

**macOS:**

```sh
.venv/bin/python 01-OS-And-Networking-Foundations/labs/orders_baseline.py --compare-sqlite
```

**Windows:**

```powershell
.\.venv\Scripts\python.exe .\01-OS-And-Networking-Foundations\labs\orders_baseline.py --compare-sqlite
```

Each app gets 50 create/read pairs from the same HTTPX client setup, one request at a time. Save the completion rate and p50/p99 alongside the workload. The call timer ends when the full HTTP response is received; the workload timer also includes the checks between calls. The lab fails the run on a reply mismatch rather than reporting partial results.

Record the untimed checks separately: after reopening, a fresh in-memory app returns `404` for the last order; the SQLite app returns `200` with the same order. SQLite also returns the original order for a same-key retry and `409` if the input changes.

This compares two **complete local API paths** in a fixed run order, not the isolated cost of a database write or server capacity under load. Use it as a reference for future comparisons on the same host; the Level 3 cache exercise counts source calls with a different, in-process workload.

### Optional: Where Is the Write Waiting?

**Five-minute self-check (no code).** `POST /orders` is quick when requests arrive one at a time, but its `p99` rises during a burst of the same kind of orders. The app still uses one SQLite file. Assume each request succeeds and uses a distinct request key, so none is a replay.

Choose two intervals to time inside each create: one to check how long it takes to get SQLite's writer slot, and one to check how long the request holds it, including commit. State where each timer starts and stops and what you'd expect to change from the quiet run to the burst under each explanation. Keep the order and its request key in one transaction.