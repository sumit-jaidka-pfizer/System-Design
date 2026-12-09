# Storage Engines and Databases

In the [Level 1 capstone](../01-OS-And-Networking-Foundations/1.6-orders-service-capstone.md), a fresh app lost its in-memory orders. Here you'll use a SQLite file to keep those records and give clients a safe way to retry a create. Along the way, separate three questions: what has been saved, what a reader can see, and what the client knows.

Start at [2.0, Tables, Queries, and Keys](2.0-tables-queries-and-keys.md), or use the [progress log](../PROGRESS.md) to resume a lesson you've started.

## Run the Labs

Run the commands from the repository root, the folder containing [ROADMAP.md](../ROADMAP.md), in PowerShell. Use the existing `.venv` if it is set up. If `.venv` is missing, create it using Python 3.14 and the Windows `py` launcher:

```powershell
py -3.14 -m venv .venv
```

If the core lab packages are missing, install them in `.venv`. These are the same packages used in Level 1:

```powershell
.\.venv\Scripts\python.exe -m pip install rich fastapi httpx uvicorn 'pydantic>=2'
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

Measure the SQLite service over real loopback HTTP. In one PowerShell terminal, start it with a **new database path** using the [capstone's server command](2.6-sqlite-orders-capstone.md#optional-try-a-stop-and-restart-over-loopback). Skip the sample client calls so the database starts empty. If you change the server port, change it in `$base` below.

In a second terminal, run 50 create/read pairs with one request in flight. Each create sends the same notebook order, and each lookup uses the ID just returned by the service:

```powershell
& {
    $base = 'http://127.0.0.1:8000'
    $body = '{"item":"notebook","quantity":1}'
    $latencies = @()

    foreach ($expectedId in 1..50) {
        $request = @{ Method = 'Post'; Uri = "$base/orders"; ContentType = 'application/json'; Body = $body }
        foreach ($expectedStatus in 201, 200) {
            if ($expectedStatus -eq 200) {
                $request = @{ Method = 'Get'; Uri = "$base/orders/$($order.id)" }
            }
            $timer = [System.Diagnostics.Stopwatch]::StartNew()
            $reply = Invoke-WebRequest @request -UseBasicParsing -TimeoutSec 5 -ErrorAction Stop
            $elapsedMs = $timer.Elapsed.TotalMilliseconds
            $order = $reply.Content | ConvertFrom-Json -ErrorAction Stop
            if ($reply.StatusCode -ne $expectedStatus -or $order.id -ne $expectedId -or
                $order.item -cne 'notebook' -or $order.quantity -ne 1) {
                throw "Expected HTTP $expectedStatus and notebook order $expectedId; received HTTP $($reply.StatusCode) and $($reply.Content)."
            }
            $latencies += $elapsedMs
        }
    }

    $sorted = @($latencies | Sort-Object)
    if ($sorted.Count -ne 100) { throw 'The workload did not complete all 100 requests.' }
    [pscustomobject]@{
        Requests          = $sorted.Count
        UnexpectedReplies = 0
        P50Ms             = [math]::Round($sorted[49], 3)
        P99Ms             = [math]::Round($sorted[98], 3)
    }
}
```

Save the output with the request mix and concurrency. The timer covers the PowerShell client's HTTP call, not the checks afterward. `P50Ms` and `P99Ms` are the 50th and 99th sorted times across both routes. If a reply or call fails, record the error; the run stops instead of reporting partial percentiles. Use the same client and a fresh database for a repeat. These timings describe this workload, not server capacity, and you can't subtract the Level 1 HTTPX timings to isolate the cost of SQLite. Stop the server with `Ctrl+C` when done.

### Optional: Where Is the Write Waiting?

**Five-minute self-check (no code).** `POST /orders` is quick when requests arrive one at a time, but its `p99` rises during a burst of the same kind of orders. The app still uses one SQLite file. Assume each request succeeds and uses a distinct request key, so none is a replay.

Choose two intervals to time inside each create: one to check how long it takes to get SQLite's writer slot, and one to check how long the request holds it, including commit. State where each timer starts and stops and what you'd expect to change from the quiet run to the burst under each explanation. Keep the order and its request key in one transaction.