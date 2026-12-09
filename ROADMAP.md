# Master System Design Roadmap: Zero to Staff+ & AI-Native Architect

## Core Path and Deep Dives

Start at `0.1`. Follow the core order listed for each level, using [PROGRESS.md](PROGRESS.md) to resume. A **Deep dive** or an optional subtopic is available when it answers a question; it is not a gate. The [core setup](README.md#local-environment-setup) supports macOS and Windows without external services.

**One evolving project:** Start with a shop that records an order and looks it up. In Level 0, the order is an example in small labs. Build the first HTTP service in `1.4`, then keep improving that same service. At each capstone, state what the service promises, choose a workload, measure the simplest version, and justify one change. Practice the [interview framework](08-Templates-And-Checklists/45-min-interview-framework.md) untimed from the first service.

**Optional integrations:** [Compare the in-memory and SQLite services over loopback](02-Storage-Engines-And-Databases/README.md#optional-measure-before-scaling) before adding infrastructure. Add native services where an experiment needs their behavior, such as testing PostgreSQL transaction contention or sharing a cache across workers. Keep the core labs and checkpoints independent of those integrations.

```mermaid
flowchart TD
  L0[Level 0: Trace an order from bytes to response] --> L1[Level 1: One HTTP orders service]
  L1 --> L2[Level 2: Save orders and test retries in SQLite]
  L2 --> L3[Level 3: Address a measured bottleneck]
  L3 --> L4[Level 4: Reason about correctness during failures]
  L4 --> L5[Level 5: Operate and recover the service]
  L5 --> L6[Level 6: Apply the method to case studies]
  L5 -.-> L7[Level 7: AI systems specialization]
```

---

## Level 0: Computer Science Foundations From Scratch (`00-CS-Foundations-From-Scratch/`)
*Core order: `0.1` through `0.5`. Each lesson has a ready-to-run experiment and one application question.*

- [x] **0.1 How a Computer Actually Runs Code**: Explain working memory versus saved data, and predict how a byte format represents a number. [Lesson](00-CS-Foundations-From-Scratch/0.1-how-a-computer-runs-code.md) · [Lab](00-CS-Foundations-From-Scratch/labs/memory_and_bytes.py).
- [ ] **0.2 Operating Systems, Processes, and Threads**: Predict which worker sees an update to a Python list. [Lesson](00-CS-Foundations-From-Scratch/0.2-operating-systems-processes-and-threads.md) · [Lab](00-CS-Foundations-From-Scratch/labs/processes_vs_threads.py).
- [ ] **0.3 Data Structures and Lookup**: Choose how to find an order, based on ordering and what must be looked up. [Lesson](00-CS-Foundations-From-Scratch/0.3-data-structures-and-lookup.md) · [Lab](00-CS-Foundations-From-Scratch/labs/order_lookup.py).
- [ ] **0.4 How Programs Talk**: Locate a program by address and port, then tell when a complete message has arrived. [Lesson](00-CS-Foundations-From-Scratch/0.4-how-programs-talk.md) · [Lab](00-CS-Foundations-From-Scratch/labs/order_message_framing.py).
- [ ] **0.5 Latency, Throughput, and Percentiles**: Explain why equal completed throughput can hide very different waits. [Lesson](00-CS-Foundations-From-Scratch/0.5-latency-throughput-and-percentiles.md) · [Lab](00-CS-Foundations-From-Scratch/labs/order_queue_latency.py).

**Before Level 1:** Trace an order ID from its bytes to the worker that handles it, then try the [five-minute debugging self-check](00-CS-Foundations-From-Scratch/README.md#before-level-1-diagnose-a-stuck-lookup). Continue with `1.0`; there is no server or database to install for Level 0.

---

## Level 1: OS, Hardware & Networking Physics (`01-OS-And-Networking-Foundations/`)
*Core order: `1.0`, `1.1`, `1.4`, `1.2`, `1.3`, `1.5`, `1.6`. Start with the [Level 1 guide](01-OS-And-Networking-Foundations/README.md). Use the connection from `0.4` to build one small service before going deeper into its OS and network behavior.*

- [ ] **1.0 CPU Cache, Memory, and I/O Primer**: Separate CPU cache lines from the OS page cache and predict how access order affects locality. [Lesson](01-OS-And-Networking-Foundations/1.0-cache-and-io-primer.md) · [Lab](01-OS-And-Networking-Foundations/labs/cache_and_io_primer.py).
- [ ] **1.1 Hardware & Latency Numbers Every Architect Must Know**: Measure several boundaries, including cached file writes versus `fsync`, and use the evidence to decide what to investigate. [Lesson](01-OS-And-Networking-Foundations/1.1-hardware-and-latency-numbers.md) · [Lab](01-OS-And-Networking-Foundations/labs/latency_benchmark.py).
- [ ] **1.4 HTTP and the First Orders API**: Trace `POST /orders` and `GET /orders/{id}` and check create, lookup, and validation responses. [Lesson](01-OS-And-Networking-Foundations/1.4-http-and-the-first-orders-api.md) · [Lab](01-OS-And-Networking-Foundations/labs/orders_api.py). Deep dive: HTTP/2, HTTP/3 and QUIC, WebSockets, SSE, gRPC, and GraphQL.
- [ ] **1.2 Waiting, Threads, and Async**: Compare serial execution, threads, and cooperative tasks for a fixed set of simulated waits. [Lesson](01-OS-And-Networking-Foundations/1.2-waiting-threads-and-async.md) · [Lab](01-OS-And-Networking-Foundations/labs/order_waits.py). Deep dive: context switching and virtual memory.
- [ ] **1.3 TCP Connections and Reuse**: Separate connection setup from request handling and count the setups reuse avoids. [Lesson](01-OS-And-Networking-Foundations/1.3-tcp-connection-reuse.md) · [Lab](01-OS-And-Networking-Foundations/labs/tcp_connection_reuse.py). Deep dive: congestion control, UDP, and TLS handshake costs.
- [ ] **1.5 DNS and Cache Lifetime**: Predict when a cached address changes after the source moves. [Lesson](01-OS-And-Networking-Foundations/1.5-dns-and-cache-lifetime.md) · [Lab](01-OS-And-Networking-Foundations/labs/dns_cache_ttl.py). Deep dive: Anycast, BGP, and Geo-DNS.
- [ ] **1.6 Level 1 Boss Fight (Spiral Capstone v1)**: Measure the same orders API over loopback HTTP and repeat a lookup after starting a fresh instance. [Lesson](01-OS-And-Networking-Foundations/1.6-orders-service-capstone.md) · [Lab](01-OS-And-Networking-Foundations/labs/orders_baseline.py).

**Before Level 2:** [Save the baseline](01-OS-And-Networking-Foundations/README.md#before-level-2-save-the-baseline). Explain what `201 Created` establishes and why it does not promise recovery across launches in this version. Keep the two HTTP routes and compare the same workload when adding SQLite storage.

---

## Level 2: Data & Storage Engine Internals (`02-Storage-Engines-And-Databases/`)
*Core order: `2.0`, `2.2`, `2.3`, `2.4`, `2.6`. Start with the [Level 2 guide](02-Storage-Engines-And-Databases/README.md). Learn to model and query the orders before studying an engine's implementation. Take `2.1` or `2.5` after `2.2` when the related questions arise.*

- [ ] **2.0 Tables, Queries, and Keys**: Model the existing `id`, `item`, and `quantity` fields in SQLite. Separate constraint checks from access paths. [Lesson](02-Storage-Engines-And-Databases/2.0-tables-queries-and-keys.md) · [Lab](02-Storage-Engines-And-Databases/labs/orders_tables.py).
- [ ] **2.2 Transactions and Isolation**: Use two real SQLite WAL connections to see snapshot reads, writer contention, and rollback. Other systems' isolation modes are a separate comparison. [Lesson](02-Storage-Engines-And-Databases/2.2-transactions-and-isolation.md) · [Lab](02-Storage-Engines-And-Databases/labs/sqlite_wal_transactions.py).
- [ ] **2.3 Replication and Stale Reads**: Compare a primary and delayed follower, and distinguish an unobserved reply from a failed write. Leaderless quorums wait until `4.3`. [Lesson](02-Storage-Engines-And-Databases/2.3-replication-and-stale-reads.md) · [Lab](02-Storage-Engines-And-Databases/labs/replica_lag.py).
- [ ] **2.4 Sharding and Hot Keys**: Compare range and hash placement for recent IDs and one popular ID. Deep dive: consistent hashing, virtual nodes, and distributed secondary indexes. [Lesson](02-Storage-Engines-And-Databases/2.4-sharding-and-hot-keys.md) · [Lab](02-Storage-Engines-And-Databases/labs/order_sharding.py).
- [ ] **2.6 Level 2 Boss Fight (Spiral Capstone v2)**: Keep the HTTP routes, move orders to a SQLite file, and verify that a committed order and its retry key survive reopening. Compare one lookup before and after an index; do not shard by default. [Lesson](02-Storage-Engines-And-Databases/2.6-sqlite-orders-capstone.md) · [Lab](02-Storage-Engines-And-Databases/labs/orders_sqlite.py).

### Optional Deep Dives

- [ ] **2.1 Pages, Logs, and Sorted Runs** (**Deep dive**): Model page updates, sorted-run writes, and compaction while holding the logical changes fixed. [Lesson](02-Storage-Engines-And-Databases/2.1-pages-logs-and-sorted-runs.md) · [Lab](02-Storage-Engines-And-Databases/labs/page_updates_vs_runs.py).
- [ ] **2.5 Orders and Analytics** (**Deep dive**): Compare the same point lookup and report in SQLite and DuckDB, and decide when separate reporting is worth the freshness cost. [Lesson](02-Storage-Engines-And-Databases/2.5-orders-and-analytics.md) · [Lab](02-Storage-Engines-And-Databases/labs/orders_analytics.py).

**Before Level 3:** [Keep the SQLite baseline](02-Storage-Engines-And-Databases/README.md#before-level-3-keep-the-sqlite-baseline). Be able to explain why an order and its request key commit together, and show how you would measure a slow read or a burst against the existing SQLite service before changing the design.

---

## Level 3: Core Distributed Building Blocks (`03-Distributed-Building-Blocks/`)
*Core order: `3.0`, `3.1`, `3.2`, `3.3`, `3.4`, `3.6`, `3.7`. Start with the [Level 3 guide](03-Distributed-Building-Blocks/README.md). Learn what each building block costs; the capstone changes only one read path in the existing service.*

- [ ] **3.0 Routing, Queues, and Pub/Sub**: Distinguish picking a worker, deferring work, and notifying subscribers. Count key movement from 2 to 3 or 4 to 5 workers with uniform hash slots. [Lesson](03-Distributed-Building-Blocks/3.0-routing-queues-and-pub-sub.md) · [Lab](03-Distributed-Building-Blocks/labs/worker_routing.py).
- [ ] **3.1 Load Balancing**: Check worker health and compare round robin with power of two choices on in-process HTTP. Deep dive: L4 versus L7, consistent hashing, Maglev, and direct server return. [Lesson](03-Distributed-Building-Blocks/3.1-load-balancing.md) · [Lab](03-Distributed-Building-Blocks/labs/l7_reverse_proxy.py).
- [ ] **3.2 Caching and Cold Bursts**: Compare cache read/write policies and count how sharing a fill limits a stampede. Separate expiry, eviction, and staleness. Optional: model an early-refresh decision. [Lesson](03-Distributed-Building-Blocks/3.2-caching.md) · [Lab](03-Distributed-Building-Blocks/labs/lru_stampede_protection.py).
- [ ] **3.3 Rate Limiting and Traffic Shaping**: Count admissions for the same burst under a token bucket and an exact sliding window. Explain what changes when the quota is shared. [Lesson](03-Distributed-Building-Blocks/3.3-rate-limiting.md) · [Lab](03-Distributed-Building-Blocks/labs/rate_limiters.py).
- [ ] **3.4 Queues and Repeated Delivery**: Queue one packing job, lose the acknowledgment, and check how many effects commit. Explain backpressure and failed jobs. Deep dive: replayable logs, consumer groups, and partition ordering. [Lesson](03-Distributed-Building-Blocks/3.4-queues-and-repeated-delivery.md) · [Lab](03-Distributed-Building-Blocks/labs/packing_jobs.py).
- [ ] **3.6 Service Boundaries and API Evolution**: Compare a modular app and independently deployed services, then check old and new readers against both versions of an orders reply. [Lesson](03-Distributed-Building-Blocks/3.6-service-boundaries-and-api-evolution.md) · [Lab](03-Distributed-Building-Blocks/labs/order_api_compatibility.py).
- [ ] **3.7 Level 3 Boss Fight (Spiral Capstone v3)**: Measure repeated reads on the SQLite orders app. Add a cache, replay the same workload, and demonstrate the new freshness failure. [Lesson](03-Distributed-Building-Blocks/3.7-orders-service-capstone.md) · [Lab](03-Distributed-Building-Blocks/labs/orders_cache_baseline.py).

### Optional Deep Dive

- [ ] **3.5 Unique ID Generators**: After `3.4`, compare UUIDv4, UUIDv7, SQLite-assigned IDs, and a Snowflake-style model. Test ordering, duplicate worker numbers, and clock setback. [Lesson](03-Distributed-Building-Blocks/3.5-unique-id-generators.md) · [Lab](03-Distributed-Building-Blocks/labs/order_id_generators.py).

**Before Level 4:** [Record the trade-off](03-Distributed-Building-Blocks/README.md#before-level-4-record-the-trade-off). Explain which work the cache removed and what a lookup could return after an update.

---

## Level 4: Distributed Systems Theory & Consensus (`04-Distributed-Systems-Internals/`)
*Core order: `4.0` through `4.6`. Start with the [Level 4 guide](04-Distributed-Systems-Internals/README.md). Follow one order through lost replies, disagreeing clocks, and a network split before reasoning about recovery.*

- [ ] **4.0 State, Retries, and Majorities**: Apply keyed creates to one register and count which replica groups must share a member. [Lesson](04-Distributed-Systems-Internals/4.0-state-retries-and-majorities.md) · [Lab](04-Distributed-Systems-Internals/labs/order_state_and_majorities.py).
- [ ] **4.1 Partial Failures and Lost Replies**: Trace delayed and lost messages in both directions. Explain why a timeout cannot tell whether an order exists. Optional: the eight fallacies, grey failures, and pauses. [Lesson](04-Distributed-Systems-Internals/4.1-partial-failures.md) · [Lab](04-Distributed-Systems-Internals/labs/order_request_failures.py).
- [ ] **4.2 Time, Clocks, and Ordering**: Compare wall and monotonic clocks, then follow a message with Lamport and vector clocks. Optional: NTP and TrueTime. [Lesson](04-Distributed-Systems-Internals/4.2-time-clocks-and-ordering.md) · [Lab](04-Distributed-Systems-Internals/labs/vector_clocks_causality.py).
- [ ] **4.3 Partitions, Quorums, and Consistency**: Explain CAP and PACELC, then test how overlapping quorums can still return inconsistent results during a pending write. Optional: session guarantees, CRDTs, sloppy quorums, hinted handoff, and read repair. [Lesson](04-Distributed-Systems-Internals/4.3-partitions-quorums-and-consistency.md) · [Lab](04-Distributed-Systems-Internals/labs/quorum_reads.py).
- [ ] **4.4 Elections and Fencing**: Count Raft-style votes in one term, then separately test a resource that rejects an older writer. Deep dive: full Raft log replication, Paxos, and lease-based locks. [Lesson](04-Distributed-Systems-Internals/4.4-elections-and-fencing.md) · [Lab](04-Distributed-Systems-Internals/labs/raft_election_and_fencing.py).
- [ ] **4.5 Distributed Transactions, Sagas, and Outbox**: Explain when 2PC blocks, then compare split and atomic writes to a local outbox and replay a checkout with compensation. [Lesson](04-Distributed-Systems-Internals/4.5-distributed-transactions-and-outbox.md) · [Lab](04-Distributed-Systems-Internals/labs/saga_orchestrator_outbox.py).
- [ ] **4.6 Level 4 Boss Fight (Spiral Capstone v4)**: Split the modeled order replicas, lose a reply, and verify that the same-key retry finds the original order. Compare a stale local lookup with refusing an unconfirmable strong lookup. [Lesson](04-Distributed-Systems-Internals/4.6-partitioned-orders-capstone.md) · [Lab](04-Distributed-Systems-Internals/labs/partitioned_orders.py).

**Before Level 5:** Be able to say what the caller knows after a timeout, which operations the isolated side must refuse, and what the replicas must remember to make a retry safe.

---

## Level 5: Production Architecture, Stream Processing, SRE & FinOps (`05-Production-And-SRE/`)
*What separates textbook diagrams from systems that survive Black Friday and don't bankrupt the company.*

- [ ] **5.0 CS Primer for Level 5 (From Scratch)**: A path that needs all 50 independent services with 99.9% availability each has joint availability of $0.999^{50} \approx 95.12\%$. Test what happens with shared failures or a fallback. Estimate how retry limits compose across layers.
- [ ] **5.1 Resiliency & Metastable Failures**: Circuit Breakers, Exponential Backoff with Full Jitter, Bulkheads, Adaptive Load Shedding, Graceful Degradation, and Retry Storms.
  - *Python Lab*: `circuit_breaker_jitter.py` (Simulate a cascading retry storm and fix it with an adaptive Circuit Breaker + Full Jitter).
- [ ] **5.2 Real-Time Stream Processing Architecture** (**Deep dive**): Flink/Kafka Streams internals, event time vs. processing time, watermarks, window types, and the scope of exactly-once processing.
  - *Python Lab*: `stream_window_watermarks.py` (Build an event-time tumbling window aggregator with watermarks and late-event side outputs).
- [ ] **5.3 Observability at Scale**: Build on the request rate, errors, and latency recorded in `1.6`. Set a target tied to users, then use logs, metrics, and traces to diagnose a known failure. Deep dive: RED/USE, tail sampling, HDR histograms, and coordinated omission.
- [ ] **5.4 Multi-Region Recovery, Migrations & Cell Architecture**: Compare active-passive and active-active, and define recovery time and tolerated data loss. Plan how to backfill, check, switch, and roll back a database migration. Deep dive: cell isolation and shuffle sharding.
  - *Planned lab*: Model how many tenants are affected by specified worker failures under two placement strategies. Vary worker and group counts instead of promising a fixed reduction.
- [ ] **5.5 Cloud FinOps & Security Architecture**: Why NAT Gateways, cross-AZ data transfer, and S3 request costs silently kill startups; Tiered Storage; API Gateway Auth (JWT vs. Opaque Tokens), mTLS, DDoS mitigation, and Envelope Encryption (KMS).

**Level 5 checkpoint:** Diagnose one injected failure in the orders service using an observed symptom. State how to recover, how to check recovery, and what the recovery costs.

---

## Level 6: Classic FAANG & Staff+ Case Studies (`06-Classic-Case-Studies/`)
*Apply the reasoning from the core path to unfamiliar systems. Use small untimed design sketches earlier; use the full interview framework here after you have practiced explaining your own decisions.*

- [ ] **6.1 Read-Heavy & Edge Systems**: URL Shortener (TinyURL) & Pastebin; Global Content Delivery Network (CDN).
- [ ] **6.2 Social & Fan-Out Systems**: Twitter/X News Feed (Push vs. Pull vs. Hybrid fan-out for celebrities).
- [ ] **6.3 Real-Time & Stateful Systems**: WhatsApp / Slack (1:1 & Group Chat, Presence, End-to-End Encryption); Live Comment Streaming (Twitch/YouTube Live at 5M concurrent viewers).
- [ ] **6.4 High-Contention & Transactional Systems**: Ticketmaster (Flash Sales / High-contention seat locking without DB meltdown); Distributed Payment System & Double-Entry Ledger (Stripe).
- [ ] **6.5 Geospatial & Matching Systems**: Uber / Lyft (QuadTrees vs. Google S2 vs. Uber H3 hexagonal spatial index, real-time driver location ingestion).
- [ ] **6.6 Massive Storage & Media Systems**: YouTube / Netflix (Chunked resumable uploads, DAG transcoding pipeline, Adaptive Bitrate HLS/DASH); Dropbox / Google Drive (Block-level delta sync, content-addressable storage).
- [ ] **6.7 Infrastructure & Search Systems**: Distributed Web Crawler; Typeahead / Autocomplete (Trie + Top-K); Distributed Task Scheduler; Notification System; Metrics Monitoring System (Prometheus/Datadog).

---

## Level 7: Modern AI-Native System Design (2026+) (`07-AI-Native-System-Design/`)
*Specialization after the core path. After `7.0`, start with a small serving or retrieval baseline and define how to measure its quality, latency, and cost. Deep inference and index internals are choices, not prerequisites for every AI design.*

- [ ] **7.0 CS & Math Primer for AI Systems (From Scratch)**: What is a Token, what is a Vector/Embedding (turning meaning into a list of numbers / GPS coordinates in meaning-space), Dot Product / Cosine Similarity, and Matrix Multiplication on GPUs vs. CPUs.
  - *Python Lab*: `7.0_vectors_and_embeddings_from_scratch.py` (Plot word vectors in 3D/ND using `numpy` and find similar meanings with 5 lines of math).

- [ ] **7.1 LLM Inference Serving at Scale**: Prefill (compute-bound) vs. Decode (memory-bandwidth bound), KV-Cache architecture, PagedAttention (vLLM), Continuous Batching, Speculative Decoding, and Prefix Caching.
- [ ] **7.2 Vector Databases & Approximate Nearest Neighbor (ANN) Internals**: Flat Index vs. IVF (Inverted File) vs. **HNSW (Hierarchical Navigable Small World)** graphs, Product Quantization (PQ), and Hybrid Search (BM25 + Dense Embeddings + Reciprocal Rank Fusion).
  - *Python Lab*: `hybrid_search_rrf.py` (Implement BM25 keyword search + Cosine vector similarity + Reciprocal Rank Fusion from scratch).
- [ ] **7.3 Production RAG & Knowledge Ingestion Pipelines**: Semantic chunking, embedding drift, Document ACLs (Security trimming in vector search), Reranking pipelines, and Semantic Caching.
- [ ] **7.4 Multi-Agent Orchestration & Durable Execution**: Designing fault-tolerant agentic workflows (Temporal-style durable execution), Tool-Call sandboxing, human-in-the-loop state machines, and context window compaction.
- [ ] **7.5 AI Gateway, Guardrails & Token FinOps**: Token-based rate limiting (TPM/RPM), Semantic Router (routing easy queries to small models, hard to frontier models), PII scrubbing, Prompt Injection firewalls, and LLM Evaluation/Observability pipelines.

---

## Level 8: Templates, Trade-off Matrices & Mock Interviews (`08-Templates-And-Checklists/`)
*Reference materials available from the first design; not another prerequisite level.*

- `45-min-interview-framework.md`: Your repeatable step-by-step blueprint for any design question.
- `latency-and-capacity-cheatsheet.md`: Powers of 2, latency numbers, QPS-to-storage formulas.
- `technology-tradeoff-matrix.md`: When to choose X over Y (Kafka vs. RabbitMQ, Postgres vs. Cassandra, Redis vs. Memcached).
- `mock-interview-log.md`: Scorecard and feedback from our simulated mock interviews.
