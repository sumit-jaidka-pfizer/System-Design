# OS and Networking Foundations

Build on [Level 0](../00-CS-Foundations-From-Scratch/README.md) by measuring where an order spends time, then follow it through a small HTTP service. Finish by comparing a successful lookup in the running service with the same lookup in a fresh instance.

## Run the Labs

Run the commands from the repository root in PowerShell. Use the existing `.venv` if it is set up. On a fresh checkout with Python 3.14 and the Windows `py` launcher installed:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install rich fastapi httpx uvicorn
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

Timing tables show example runs; compare shapes and counts before comparing absolute times. Use the [progress log](../PROGRESS.md) to resume a mentorship session and the [curriculum roadmap](../ROADMAP.md) to continue with Level 2.