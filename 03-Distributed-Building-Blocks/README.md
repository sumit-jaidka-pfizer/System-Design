# Distributed Building Blocks

Start with the [Level 2 SQLite orders service](../02-Storage-Engines-And-Databases/2.6-sqlite-orders-capstone.md). Before adding a component, ask which thing needs to change: where a request goes, how much work the service accepts, when that work runs, or how often it has to reach the database.

## Run the Labs

Use the existing `.venv` and run the commands from the repository root in PowerShell. On a fresh checkout with Python 3.14 and the Windows `py` launcher installed:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install rich fastapi httpx uvicorn fakeredis 'pydantic>=2'
```

No Docker, Redis server, or message broker is needed. The labs use models, in-process HTTP, and temporary SQLite databases. Start with:

```powershell
.\.venv\Scripts\python.exe .\03-Distributed-Building-Blocks\labs\worker_routing.py
```

## Core Path

For each lesson, make a prediction, run the lab, and explain what caused the result. Name what was measured and what was simulated.

| Lesson | The question to answer | Lab |
| :--- | :--- | :--- |
| [3.0 Routing, Queues, and Pub/Sub](3.0-routing-queues-and-pub-sub.md) | Which keys move when a worker is added? | [Remainder routing](labs/worker_routing.py) |
| [3.1 Load Balancing](3.1-load-balancing.md) | How do health and unfinished work affect the next routing choice? | [HTTP proxy](labs/l7_reverse_proxy.py) |
| [3.2 Caching and Cold Bursts](3.2-caching.md) | How many source reads does a cold burst cause? | [Shared cache fill](labs/lru_stampede_protection.py) |
| [3.3 Rate Limiting and Traffic Shaping](3.3-rate-limiting.md) | Which requests fit a refill budget versus a rolling count? | [Burst admissions](labs/rate_limiters.py) |
| [3.4 Queues and Repeated Delivery](3.4-queues-and-repeated-delivery.md) | Why can the same delivery appear twice without twice the effect? | [Packing jobs](labs/packing_jobs.py) |
| [3.6 Service Boundaries and API Evolution](3.6-service-boundaries-and-api-evolution.md) | Can the old client and new service still talk? | [JSON compatibility](labs/order_api_compatibility.py) |
| [3.7 Orders Service Capstone](3.7-orders-service-capstone.md) | Which work does a cache remove, and which failure does it add? | [SQLite read comparison](labs/orders_cache_baseline.py) |

After `3.4`, take [3.5, Unique ID Generators](3.5-unique-id-generators.md) when you need to choose how different workers name records. Its [ID lab](labs/order_id_generators.py) uses Python 3.14's UUIDv7 support and a simulated clock setback. It is not a gate for the core path.

Use the [progress log](../PROGRESS.md) to resume a mentorship session and the [roadmap](../ROADMAP.md) to continue with Level 4.