# OS and Networking Foundations

Build on [Level 0](../00-CS-Foundations-From-Scratch/README.md) by following an order through a small HTTP service. By the end, you can separate three kinds of evidence: whether the API gives the right reply, how long the request takes, and whether a fresh instance can still find the order.

Start at [1.0, CPU Cache, Memory, and I/O Primer](1.0-cache-and-io-primer.md), or use the [progress log](../PROGRESS.md) to resume a lesson you've started.

## Run the Labs

Run the commands from the repository root, the folder containing [ROADMAP.md](../ROADMAP.md), in PowerShell. Use the existing `.venv` if it is set up. If `.venv` is missing, create it using Python 3.14 and the Windows `py` launcher:

```powershell
py -3.14 -m venv .venv
```

If the lab packages are missing, install them in `.venv`:

```powershell
.\.venv\Scripts\python.exe -m pip install rich fastapi httpx uvicorn 'pydantic>=2'
```

Start with the cache model:

```powershell
.\.venv\Scripts\python.exe .\01-OS-And-Networking-Foundations\labs\cache_and_io_primer.py
```

You do not need Docker, a database, or a remote server. Labs that use real sockets listen only on your computer. The DNS exercise is a simulation and makes no DNS queries.

## Lesson Path

Build the API in `1.4` before taking `1.2` and `1.3`; those lessons explain costs you can then recognize in the service.

| Lesson | What you will be able to explain | Lab |
| :--- | :--- | :--- |
| [1.0 CPU Cache, Memory, and I/O Primer](1.0-cache-and-io-primer.md) | Why changing only access order can change cache fills. | [One-line cache model](labs/cache_and_io_primer.py) |
| [1.1 Hardware and Latency Numbers](1.1-hardware-and-latency-numbers.md) | What a measurement includes and what a file sync confirms. | [Boundary benchmark](labs/latency_benchmark.py) |
| [1.4 HTTP and the First Orders API](1.4-http-and-the-first-orders-api.md) | What create and lookup responses promise an HTTP client. | [In-process API contract](labs/orders_api.py) |
| [1.2 Waiting, Threads, and Async](1.2-waiting-threads-and-async.md) | When overlapping waits helps a batch without making one operation faster. | [Wait overlap](labs/order_waits.py) |
| [1.3 TCP Connections and Reuse](1.3-tcp-connection-reuse.md) | Which setup work an open connection saves and which work remains. | [Loopback connection reuse](labs/tcp_connection_reuse.py) |
| [1.5 DNS and Cache Lifetime](1.5-dns-and-cache-lifetime.md) | When a resolver can still return a previous address. | [Modeled DNS cache](labs/dns_cache_ttl.py) |
| [1.6 Orders Service Capstone](1.6-orders-service-capstone.md) | What the baseline says about timing and what only the fresh-instance check reveals. | [Loopback HTTP baseline](labs/orders_baseline.py) |

## Put It Together: Create, Read, and Recheck

1. **Check the reply (1.4).** Create a notebook order with `POST /orders`. The API returns `201 Created` and an ID. The client asks for that ID with `GET /orders/{id}` and gets the same order back. The in-process lab checks the contract without opening a TCP connection.
2. **Add the real connection (1.6).** The capstone sends the same kinds of requests over TCP to `127.0.0.1`. Each timed call now includes the local HTTP and socket path. The first call also opens a connection; later calls can reuse it. The client already has an IP address, so there's no DNS name to look up.
3. **Change the instance (1.6).** After the 50 create/read pairs, the capstone repeats `GET /orders/50` before stopping the original service and again on a fresh app. Keep that result separate from the timings: a fast reply does not establish that a new instance can recover the order.

Before comparing timings, check what was timed and what counts as one sample. The boundary benchmark in `1.1` ranks five **batch averages** per operation. The capstone in `1.6` ranks 100 **individual HTTP calls** across both routes. Those percentiles describe different things.

## Before Level 2: Save the Baseline

Keep the capstone's workload, timings, and count of unexpected responses together. Also record the two statuses for the same lookup before and after changing the app instance. In [2.0, Tables, Queries, and Keys](../02-Storage-Engines-And-Databases/2.0-tables-queries-and-keys.md), you'll model the same orders in SQLite. When you later compare timings, keep the request mix, concurrency, and timer boundaries the same.

### Optional: Spot the Unfair Benchmark

**Five-minute self-check (no code).** A teammate benchmarks the in-memory orders service with one request in flight and a SQLite version with up to eight requests in flight. The client-side `p99` changes, and the teammate credits the difference entirely to SQLite.

Design a two-run comparison that isolates the storage change. State what you'd keep fixed, when you'd start and stop the timer for each request, and what the original comparison can't tell you.