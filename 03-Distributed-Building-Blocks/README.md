# Distributed Building Blocks

Build on the [Level 2 SQLite orders service](../02-Storage-Engines-And-Databases/2.6-sqlite-orders-capstone.md). Before adding a component, ask which thing needs to change: where a request goes, how much work the service accepts, when that work runs, or how often it has to reach the database.

Start at [3.0, Routing, Queues, and Pub/Sub](3.0-routing-queues-and-pub-sub.md), or use the [progress log](../PROGRESS.md) to resume a lesson you've started.

## Run the Labs

Run the commands from the repository root, the folder containing [ROADMAP.md](../ROADMAP.md), in PowerShell. Use the existing `.venv` if it is set up. If `.venv` is missing, create it using Python 3.14 and the Windows `py` launcher:

```powershell
py -3.14 -m venv .venv
```

If the lab packages are missing, install them in `.venv`. `fakeredis` lets the cold-burst lab use a cache without a Redis server:

```powershell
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

## Put It Together: Fewer Origin Reads, One Stale Copy

The [capstone](3.7-orders-service-capstone.md) uses the same SQLite app for both runs. The caller makes 80 lookups for order `1`, 16 for order `2`, and four for missing order `99`. Each lookup needs the order or a not-found reply, so deferring work to a background queue isn't the change being tested.

1. **Count the repeated work.** Without a cache, all 100 `GET` requests reach the SQLite-backed app.
2. **Change only the read path.** Start with an empty cache that stores successful replies. One request per existing ID fills its entry. The four `404` replies aren't cached, so those requests still reach the app. The caller gets the same 100 replies, but the read path sends only six `GET` requests to the app.
3. **Test what can go wrong.** After a database correction changes order `1`'s quantity from `1` to `3`, the cache can still return `1`. The lab manually removes that one copy and the next lookup fetches `3`. This checks one local copy, not a policy that keeps every copy current.

## Before Level 4: Record the Trade-off

Keep the workload, calls to the SQLite-backed app with and without caching, and the quantities each path returned after the correction. The call counts tell you which work was avoided. The correction tells you what the cached reply can get wrong; it takes a separate check.

Continue with [4.0, State, Retries, and Majorities](../04-Distributed-Systems-Internals/4.0-state-retries-and-majorities.md). Level 4 asks what a service can promise when copies disagree or messages don't arrive.

### Optional: Will the Cache Still Help?

**Five-minute self-check (no code).** Keep the capstone workload at 100 lookups, one at a time. This time, request each of 96 distinct existing orders once. The other four lookups still ask for missing order `99`. The cache starts empty and still saves only successful replies.

Predict how many `GET` requests reach the SQLite-backed app with and without the cache. Use the difference to decide whether caching is worth the risk of stale replies for this workload.