# Async Programming Curriculum Plan

> **Document status:** Approved on 2026-12-16 (revision 2). On 2026-12-29 the learner asked for the remaining lessons to be built ahead of teaching ([Section 17](#17-build-order-after-approval)); [PROGRESS.md](PROGRESS.md) records what exists.
>
> **Track code:** `AP`
>
> **Default delivery style:** Language-neutral ideas first, checked with small Python labs (deterministic models first, Python's real runtime only when the result depends on it); other languages last
>
> **Relationship to the main track:** [Lesson 1.2](../01-OS-And-Networking-Foundations/1.2-waiting-threads-and-async.md) is a short introduction. This is the full standalone deep track.

---

## Review Summary

| Part | Planned size |
| :--- | :--- |
| Core lessons | 26, in three milestones ([Section 3](#3-entry-prerequisites-milestones-and-reuse)) |
| Optional lessons | 5: actors (`AP 1.8`), reactive streams (`AP 1.9`), green and virtual threads (`AP 1.10`), overload control (`AP 3.3`), and the pattern catalog (`AP 3.7`) |
| Language chapters | Python (`AP 4.1`) and Java (`AP 4.4`); the rest are optional |
| Capstones | Capstone 4, the Resilient Order Fulfillment Coordinator; the other three are optional |
| Practice bank | 100 exercises, 24 bug hunts, 12 architecture drills, 12 translation drills, and 12 mock-interview prompts; each item has one home |
| Core environment | Python 3.14 and Rich only (the README's Starter profile); no service, network access, or second-language toolchain |

**Approved on 2026-12-16.** The learner chose the core/optional split, the 36-item completion bar, and Java, and asked the mentor to decide the rest for good learning. Every decision and its reason is in [Section 18](#18-review-checklist-for-this-plan).

---

## 1. Why This Track Exists

Asynchronous programming is often taught as syntax:

- JavaScript: `Promise` and `async/await`
- Python: `asyncio`
- Go: goroutines and channels
- Java: futures and virtual threads
- Rust: `Future`, `poll`, and an async runtime

Syntax-first teaching causes common failures:

- confusing concurrency with parallelism;
- treating `async` as a synonym for "faster";
- blocking an event-loop thread;
- assuming code on one event-loop thread cannot race;
- creating more tasks than a downstream service can handle;
- assuming a timeout automatically cancels work;
- leaking tasks or leaving resources open;
- fixing races with locks placed without an ownership model;
- using shared-memory techniques when message passing is simpler;
- benchmarking completion time without measuring wait time, queue time, overload, or timer accuracy.

This track starts with the behavior of a running operation, not a keyword.

By the end, the learner should be able to:

1. draw a correct timeline for multiple operations;
2. distinguish blocking, non-blocking, asynchronous, concurrent, and parallel;
3. classify a workload as CPU-bound, I/O-bound, mixed, or memory/lock-bound;
4. explain callbacks, futures, promises, coroutines, threads, processes, channels, actors, reactive streams, and green threads as different mechanisms for managing unfinished work;
5. choose a technique from workload shape, failure mode, compatibility, and resource limits;
6. implement correct fan-out, fan-in, deadlines, cancellation, cleanup, and bounded concurrency;
7. identify races (including races between suspension points on one thread), deadlocks, starvation, leaks, and event-loop blocking;
8. measure concurrency without confusing throughput, latency, utilization, or speedup;
9. transfer the same design across multiple languages and name semantic differences;
10. defend an async production design using an ownership, failure, shutdown, and observability plan.

```mermaid
flowchart LR
    A[Language-neutral behavior] --> B[Continuation and execution techniques]
    B --> C[Correct composition]
    C --> D[Performance and failure behavior]
    D --> E[Language implementations]
    E --> F[Production capstones]
```

---

## 2. Scope

### In scope

- Local asynchronous and concurrent programming
- Waiting, scheduling, interleaving, and parallel execution
- CPU-bound, I/O-bound, and mixed workloads
- Callbacks, completion callbacks, futures/promises, coroutines, and `async/await`
- OS threads, processes, thread pools, process pools, and worker pools
- Event notification, non-blocking I/O, readiness, and event loops
- Green threads, fibers, virtual threads, channels, actors, and reactive streams
- Task graphs, fan-out/fan-in, aggregation, dependency ordering, and cancellation
- Shared-state coordination: mutexes, semaphores, condition variables, barriers, and ownership
- Backpressure, bounded queues, rate limiting, overload, and graceful degradation
- Deadlines, timeouts, retries, idempotency, cleanup, and resource lifetime
- Structured concurrency and task ownership
- Benchmark design, deterministic simulation, tracing, and concurrency testing
- Python implementation plus translation to JavaScript/TypeScript, Go, Java, C#, Rust, and C++

### Deliberately deferred

- Distributed consensus, distributed transactions, and distributed exactly-once claims
- Kafka, RabbitMQ, or broker-specific APIs
- Database internals beyond the concurrency behavior needed by an exercise
- Framework-specific web or UI tutorials
- Lock-free algorithms beyond an optional advanced introduction
- GPU programming
- Kernel implementation details beyond the minimum needed to predict scheduling and I/O behavior

Distributed asynchrony will be named where relevant, but a learner will not need an external broker, database, cloud account, Docker container, or VM to complete the core track.

---

## 3. Entry Prerequisites, Milestones, and Reuse

### Minimum prerequisite

The learner should be able to read a small function, a loop, a queue, and a dependency such as "B starts after A."

No prior thread, promise, callback, or `async/await` knowledge is required.

### Recommended system design preparation

These are helpful but not hard blockers:

- [Processes and Threads](../00-CS-Foundations-From-Scratch/0.2-operating-systems-processes-and-threads.md)
- [Latency, Throughput, and Percentiles](../00-CS-Foundations-From-Scratch/0.5-latency-throughput-and-percentiles.md)
- [CPU Cache, Memory, and I/O Primer](../01-OS-And-Networking-Foundations/1.0-cache-and-io-primer.md)
- [The First Orders API](../01-OS-And-Networking-Foundations/1.4-http-and-the-first-orders-api.md)

When a learner has not completed one of these, the relevant lesson will provide a focused recap rather than assuming the missing vocabulary. Main lesson `0.2` is the most useful one to finish first: `AP 0.2`, `AP 1.4`, and `AP 1.5` build on its thread-versus-process lab.

### Milestones

The core path has three stopping points. Each is a useful place to pause, return to the main track, and resume later.

| Milestone | Core lessons | The learner can... | Interview prompts |
| :--- | :--- | :--- | :--- |
| A. Explain the mechanisms | `AP 0.1`-`AP 1.7` (12) | Draw a timeline, tell concurrency from parallelism, and explain callbacks, futures, coroutines, threads, processes, event loops, and channels as ways to manage unfinished work | `M02`, `M03`, `M05` |
| B. Write correct async code | `AP 2.1`-`AP 2.9` (9) | Own every task, compose results, cancel and clean up, protect invariants, bound queues, and retry without duplicate effects | `M04`, `M06`, `M08`, `M10`, `M11` |
| C. Operate it | `AP 3.1`, `AP 3.2`, `AP 3.4`-`AP 3.6` (5) and `AP 4.1` | Find event-loop blocking, measure honestly, reconstruct a failure from a trace, reproduce a race, shut down cleanly, and map all of it onto Python's `asyncio` | `M01`, `M07`, `M09`, `M12` |

After reaching a milestone, run `/review-drill Async Programming` on its interview prompts, three at a time. After Milestone C, also run one full `/mock-interview` on architecture drill `A04`. Track completion adds the Java chapter (`AP 4.4`), 36 practice items, and Capstone 4 ([Section 13](#13-assessment-and-completion-rules)). Optional lessons can be taken any time after their prerequisites and never block a milestone.

### Build on lessons that already exist

These workspace lessons already teach part of this track. Use them as the recap or the "go deeper" link, and reuse their vocabulary and labs rather than re-teaching them.

| Existing lesson | What it already teaches | Used by |
| :--- | :--- | :--- |
| Main [0.2](../00-CS-Foundations-From-Scratch/0.2-operating-systems-processes-and-threads.md) | Which worker can see an order in a shared list: a thread vs a spawned process | `AP 0.2`, `AP 1.4`, `AP 1.5` |
| Main [0.5](../00-CS-Foundations-From-Scratch/0.5-latency-throughput-and-percentiles.md) | How a burst raises response time while throughput stays the same; percentiles | `AP 0.5`, `AP 3.2` |
| Main [1.2](../01-OS-And-Networking-Foundations/1.2-waiting-threads-and-async.md) and its [lab](../01-OS-And-Networking-Foundations/labs/order_waits.py) | Serial, thread-pool, and semaphore-bounded async runs of eight identical waits | `AP 0.2`, `AP 1.6`, `AP 4.1` (reuse the lab) |
| Main [3.2](../03-Distributed-Building-Blocks/3.2-caching.md) | How many source reads a burst causes when a popular entry is missing | `AP 3.7` single-flight (`E65`, `A08`) |
| Main [3.3](../03-Distributed-Building-Blocks/3.3-rate-limiting.md) | Admitting requests by a refill budget or a rolling count | `AP 2.7`, `AP 3.3` |
| Main [3.4](../03-Distributed-Building-Blocks/3.4-queues-and-repeated-delivery.md) and [4.1](../04-Distributed-Systems-Internals/4.1-partial-failures.md) | Repeated delivery without a repeated effect, and what a timeout does not tell a caller | `AP 2.8`, which keeps to the in-process part |
| Design Patterns [2.1 State](../Design-Patterns/02-Coordinate-Behavior/2.1-state.md) | Transition tables vs state objects | `AP 0.4` |
| Design Patterns [2.2 Observer](../Design-Patterns/02-Coordinate-Behavior/2.2-observer.md) | Listeners, and what happens when one fails | `AP 1.1` |
| Design Patterns [2.3 Command](../Design-Patterns/02-Coordinate-Behavior/2.3-command.md) | Work packaged so a worker can run it later | `AP 1.4` |
| Design Patterns [6.3 Mediator](../Design-Patterns/06-Optional-Behavioral/6.3-mediator.md) | Confirmations that arrive in either order | `AP 2.2` |

---

## 4. Teaching Rules for Every Lesson

Every lesson will follow the repository's six-step pedagogical loop:

### Step 0: From-scratch primer

Each lesson starts with:

- a plain-English situation, usually an orders desk, restaurant, warehouse, delivery fleet, or call center;
- a vocabulary table with no circular definitions;
- a prediction question before code appears.

Example vocabulary in early lessons:

| Term | Plain-English meaning |
| :--- | :--- |
| Operation | A piece of work with a start, possible wait, and completion |
| Wait | Time during which one operation cannot currently advance |
| Blocking call | A call that stops that execution context from doing the next step until the call returns |
| Ready work | Work whose next instruction can run now |
| Scheduler | The rule or component that chooses which ready work runs next |
| Completion | A result, error, or cancellation that says an operation has stopped |
| Side effect | A change observable outside the current operation |

### Step 1: First-principles model

Each lesson includes:

- one observable core outcome;
- a small operation timeline or Mermaid diagram;
- a side-by-side comparison with at least two approaches;
- a link to the orders service so the mechanic is concrete.

### Step 2: Under the hood

The lesson explains only the internal mechanics needed to predict behavior:

- operating system vs user-space responsibility;
- how a continuation records "where to resume";
- how readiness is registered and delivered;
- what owns task cancellation and child tasks;
- where queues and limits exist;
- what is guaranteed about ordering and memory visibility.

Equations are included only when they help a decision:

$$
T_{critical} = \max(T_1,\ldots,T_n)
$$

for simultaneous independent waits, and:

$$
L = \lambda W
$$

for Little's Law, where $L$ is average items in the system, $\lambda$ is arrival/completion rate, and $W$ is average time in the system.

The lesson will say which assumptions make the equation valid.

### Step 3: Contrast-driven lab

Every lesson, core or optional, gets one comparison lab. A lab will:

1. show a prediction prompt before results;
2. keep inputs and completion criteria identical across approaches;
3. bound concurrency and state the bound explicitly;
4. use a virtual clock when timing is not what the lesson needs to prove;
5. use a Rich table and a Key Architect Insight;
6. label the result as a deterministic model, local observation, or real integration;
7. state what it did not measure;
8. clean up tasks, threads, sockets, files, and temporary state;
9. check its own results with assertions, as the existing Design Patterns labs do;
10. stay within the safety caps in [Section 14](#14-lab-rules-and-environment).

**Model first; real runtime when it matters.** `AP 0` labs are plain-Python models with no `asyncio`. From `AP 1` on, a lab may add Python's real mechanism (`threading`, `concurrent.futures`, or `asyncio`) as another column when real behavior can differ from the model, such as a timed-out thread that still finishes its side effect. The lesson's Step 0 table defines each API name the lab uses; `AP 4.1` maps the full Python API later.

### Step 4: Structured note

Each note follows the repository [lesson note template](../08-Templates-And-Checklists/lesson-note-template.md): prerequisite, one core outcome, primer, mental model, mechanism and assumptions, prediction and lab result, and one unanswered challenge. Two track-specific additions go in Section 5 of the note: one or two recommended items from the lesson's **Practice** list, and one transfer decision (what would change in another runtime).

### Step 5: Socratic stop

Every lesson ends with one unanswered question, saved in Section 4 of its note. The track's `PROGRESS.md` links that note under **Lesson Checkpoints** as **Awaiting answer** and points **Next action** to it, as [AGENTS.md](../AGENTS.md) describes. No answer appears in the same turn.

---

## 5. Curriculum Map

```mermaid
flowchart TD
    Z[AP 0: Behavior and timelines] --> A[AP 1.1-1.7: Execution mechanisms]
    A --> B[AP 2: Composition and correctness]
    B --> C[AP 3.1, 3.2, 3.4-3.6: Operations]
    C --> P[AP 4.1: Python]
    P --> L[AP 4.4: Java]
    P --> E[One capstone]

    A -.-> O1[Optional: AP 1.8-1.10]
    C -.-> O2[Optional: AP 3.3 and AP 3.7]
    A -.-> Q[Milestone mock interviews and recall drills]
    B -.-> Q
    C -.-> Q
```

### Size

| Part | Core | Optional |
| :--- | :--- | :--- |
| Foundations (`AP 0`) | 5 lessons | None |
| Mechanisms (`AP 1`) | 7 lessons | 3 lessons |
| Correctness (`AP 2`) | 9 lessons | None |
| Operations (`AP 3`) | 5 lessons | 2 lessons |
| Language chapters (`AP 4`) | Python (`AP 4.1`) and Java (`AP 4.4`) | `AP 4.2`, `AP 4.3`, and `AP 4.5`-`AP 4.8` |
| Capstones | One | The other three |

### Practice size

- 31 lesson labs: 26 core and 5 optional ([Section 9](#9-planned-lab-catalog))
- 100 exercises (`E01`-`E100`), 24 bug hunts (`B01`-`B24`), 12 architecture drills (`A01`-`A12`), 12 translation drills (`L01`-`L12`), and 12 mock-interview prompts (`M01`-`M12`)
- Each item has exactly one home: a lesson's **Practice** line, a language chapter's **Drills** line, a capstone's **Warm-up** or **Exercise** line, or the milestone table for `M` prompts

Optional deep dives do not block the core path.

---

## 6. Detailed Lesson Plan

Lessons marked **(Optional)** are named alternatives or deep dives; they never block a milestone or a capstone. Each **Practice** line lists the lesson's home items from [Section 10](#10-exercise-and-problem-bank).

## Phase AP 0 - Language-Neutral Foundations

### AP 0.1 - One Operation Over Time

**Core outcome:** Identify the start, wait, resume, result, error, and side effect of one operation.

**Topics**

- Call, instruction, result, and error
- Waiting on another operation
- Blocking the current execution context
- Separating an operation's completion from its externally visible side effect
- Three things people mean by "synchronous": the caller waits, the result is checked at once, or the code only looks sequential

**Primary lab:** `operation_timeline.py`

The learner models an order lookup as discrete states and creates a timeline with a simulated dependency.

**Practice:** E01, E04

**Mastery check:** Given an operation description, the learner marks the exact point at which the caller may move on and the exact point at which the side effect is complete.

---

### AP 0.2 - Sequence, Concurrency, and Parallelism

**Core outcome:** Explain overlap without confusing it with simultaneous CPU execution.

**Topics**

- Sequential execution
- Interleaving on one CPU
- Parallel work on multiple CPUs
- Concurrency as a property of a design, parallelism as an execution property
- One task, many instructions, many tasks, many workers

**Primary lab:** `concurrency_vs_parallelism.py`

The same five independent waits and five CPU work units are rendered as timelines for one worker, concurrent tasks, and several workers.

**Practice:** E02, E03, E05, E06

**Mastery check:** Produce a trace that is concurrent but not parallel, and a trace that is parallel but has no useful latency improvement.

---

### AP 0.3 - Workload Shapes: CPU, I/O, and Mixed Work

**Core outcome:** Predict whether overlapping waits, adding CPU workers, or reducing contention will shorten a batch, from what each operation waits for.

**Topics**

- CPU-bound work
- I/O-bound work
- Memory-bound and lock-contention-bound work
- Fixed cost vs wait-dominated cost
- Cooperative scheduling and yielding
- When more concurrency increases contention instead of progress

**Primary lab:** `workload_shapes.py`

The learner changes one ratio between CPU work and simulated I/O wait while keeping total operation count fixed.

**Practice:** E09, E10

**Mastery check:** Given a CPU-dominated workload card, explain why adding concurrent tasks on one worker cannot shorten the batch, and name the resource that would have to grow instead.

---

### AP 0.4 - Continuations and State Machines

**Core outcome:** Describe an async operation as explicit state plus a continuation.

**Topics**

- Program counter and "where to resume"
- Start/pause/resume/completion
- Continuation functions and state
- Why `await` is not an instruction that magically makes work non-blocking
- How syntax is compiled or transformed into a state machine

**Primary lab:** `manual_coroutine_state_machine.py`

The learner rewrites one two-step operation as states `START`, `WAITING`, and `DONE`, then connects it to a tiny scheduler.

**Practice:** E11, E12

**Mastery check:** Turn a pseudocode async function into explicit states and predict its timeline when resumed out of order.

---

### AP 0.5 - Timelines, Critical Paths, and Queue Cost

**Core outcome:** Estimate which work determines batch completion and which work only increases queued concurrency.

**Topics**

- Task dependency graphs
- Critical path
- Serial time and overlap time
- Concurrency limit
- Arrival rate, service time, utilization, and Little's Law
- Queue delay vs operation delay
- Head-of-line blocking

**Primary lab:** `critical_path_and_queue.py`

The learner compares independent fan-out with chained dependencies and then adds a bounded worker pool.

**Equations**

$$
T_{serial} = \sum_i T_i
$$

For fully independent operations with enough workers and no overhead:

$$
T_{batch} \approx \max_i T_i
$$

For a stable queue:

$$
L = \lambda W
$$

**Practice:** E07, E08, E73, E74

**Mastery check:** Compute the longest dependency path, then explain why doubling workers does not necessarily reduce it.

---

## Phase AP 1 - Mechanisms and Execution Techniques

The goal of this phase is not to declare a universal winner. The learner will use the same workload to compare the runtime, ownership, failure, and cancellation behavior of each mechanism. `AP 1.1`-`AP 1.7` are core; `AP 1.8`-`AP 1.10` are optional alternatives, because `AP 1.7` already teaches message passing for the core path.

### AP 1.1 - Callbacks and Inversion of Control

**Core outcome:** Explain continuation passing and safely propagate completion once.

**Topics**

- Completion callback
- Callback registration
- Success/error callbacks
- Once-only callback contracts
- Callback hell as a composition problem
- Callback reentrancy and stack depth

**Lab:** `callback_orders.py`

Compare nested callbacks, named callbacks, and a small promise-like abstraction.

**Practice:** E13, E14, E15, E24, B03, B04

---

### AP 1.2 - Futures, Promises, and Completion Handles

**Core outcome:** Separate a handle to future completion from the work that performs it.

**Topics**

- Pending, fulfilled, rejected, and cancelled state
- Producer vs consumer
- Chaining and transformation
- Ownership of errors
- Unobserved failures
- One completion vs multiple values

**Lab:** `future_state_machine.py`

Implement a minimal `Future`, callback subscriptions, chaining, and explicit settlement.

**Practice:** E16, E17

---

### AP 1.3 - Coroutines and `async/await`

**Core outcome:** Explain what language syntax compiles to and when it can yield.

**Topics**

- Suspend points
- Awaitable/thenable operation
- Eager vs lazy start: a Python coroutine object does nothing until it is awaited or wrapped in a task; a JavaScript `async` function runs until its first `await`; a C# `Task` is usually already running; a Rust future does nothing until polled
- Task creation
- Local state saved across suspension
- Why an async function call may do no work until scheduled
- Blocking code inside a coroutine

**Lab:** `coroutine_scheduler.py`

Run the same event sequence as callbacks, futures, and a tiny coroutine-like scheduler.

**Practice:** E22, B01

---

### AP 1.4 - OS Threads and Thread Pools

**Core outcome:** Choose a bounded number of OS workers and state what shared state they coordinate.

**Topics**

- OS scheduler and time slices
- Kernel thread
- User work queue
- Thread-pool limits
- Blocking while another thread runs
- Context-switch cost
- Memory sharing
- Interpreter/runtime constraints: the standard CPython 3.14 build has a global interpreter lock (GIL), so threads overlap waits but do not run Python code on several cores at once; the separate free-threaded build changes that result, so a lab reports which build ran

**Lab:** `thread_pool_limits.py`

Compare one blocking worker, four reusable workers, and unbounded thread creation against the same simulated workload. The unbounded variant counts the threads it would create, or stops at a stated hard cap; it never tries to exhaust the host.

**Practice:** E25, E26

---

### AP 1.5 - Processes and Isolation

**Core outcome:** Recognize when isolation or multiple runtimes is worth process cost and serialization.

**Topics**

- Separate memory spaces
- Process startup
- Start methods: Windows and macOS default to `spawn`, which starts a fresh interpreter and re-imports the main module, so a lab needs an `if __name__ == "__main__":` guard and picklable, top-level functions
- IPC and serialization
- Process pools
- Crash isolation
- CPU parallelism
- Data copying

**Lab:** `process_isolation_model.py`

Compare tasks with shared mutable state, worker-thread sharing, and message-based process work. The default lab uses a deterministic model and local interpreter processes only. An optional column adds Python 3.14's `InterpreterPoolExecutor`, which runs isolated interpreters inside one process.

**Practice:** E27, B08

---

### AP 1.6 - Non-Blocking I/O and Event Loops

**Core outcome:** Explain how many unfinished I/O waits can be managed by a small readiness scheduler.

**Topics**

- Blocking read/write
- Non-blocking operation
- Readiness notification
- Socket and timer registration
- Ready queue, timer queue, I/O poll, and callbacks
- Event-loop turns
- Readiness APIs (`select`, `poll`, `epoll`, `kqueue`) report that an operation can proceed now; completion APIs (Windows IOCP, Linux `io_uring`) report that it has finished
- Python's default event loop differs by host: `ProactorEventLoop` (IOCP) on Windows, and a selector loop (`kqueue`) on macOS

**Lab:** `tiny_event_loop.py`

Implement a virtual event loop with ready, timer, I/O-ready, and cancelled work queues.

**Optional deep dive:** A read-only comparison of readiness-based and completion-based OS APIs.

**Practice:** E28, E29, E30

---

### AP 1.7 - Channels and Communicating Sequential Processes

**Core outcome:** Coordinate tasks through bounded communication rather than arbitrary shared state.

**Topics**

- Sender, receiver, and message
- Unbuffered and buffered channels
- Send/receive ownership
- Channel closure
- Fan-out and fan-in
- Backpressure
- `select`/multi-way wait at the concept level
- A forgotten or stopped receiver: a send that can never complete is a deadlock even with no locks

**Lab:** `channel_pipeline.py`

Build the same three-stage orders pipeline with shared memory and with a bounded channel.

**Practice:** E33, E34, E48, E63

---

### AP 1.8 - Actors and Message Passing (Optional)

**Core outcome:** Decide when serializing state changes behind a mailbox makes invariants easier.

**Prerequisite:** `AP 1.7`; best after `AP 2.5`, whose locks the lab compares against.

**Topics**

- Actor identity
- Mailbox
- One actor processes one message at a time
- Location transparency vs hidden distribution
- Request/reply
- Mailbox overflow and backpressure
- Actor restart and message duplication as explicit policies

**Lab:** `actor_order_state.py`

Compare lock-based stock updates and a single owner actor.

**Practice:** E35, E46, E96

---

### AP 1.9 - Reactive Streams and Backpressure (Optional)

**Core outcome:** Represent asynchronous sequences whose consumer controls demand.

**Prerequisite:** `AP 1.7`; best after `AP 2.3` and `AP 2.7`, which its cancellation and backpressure items assume.

**Topics**

- One value vs stream of values
- Push and pull
- Subscription lifecycle
- Demand/request units
- Bounded buffering
- Cancellation propagation
- Error terminal event
- Hot vs cold stream at a conceptual level

**Lab:** `reactive_inventory_stream.py`

A producer with configurable speed emits order events, and learners test unbounded buffering, dropping, and demand-driven consumption.

**Practice:** E23, E98

---

### AP 1.10 - Green Threads, Fibers, and Virtual Threads (Optional)

**Core outcome:** Separate logical thread syntax from the physical scheduling resource.

**Prerequisite:** `AP 1.4` and `AP 1.6`.

**Topics**

- Runtime-managed stacks and contexts
- M:N scheduling
- Blocking syscall integration
- Cooperative vs preemptive runtime behavior
- Millions of logical tasks vs constrained external resources
- Stack growth and pinning (one logical thread holding its carrier); pinning rules change between releases, for example JDK 24 stopped pinning a virtual thread inside `synchronized`

**Lab:** `green_thread_scheduler_model.py`

Map many logical workflows onto a fixed number of carriers and compare I/O waits, CPU work, and queue time.

**Practice:** E36

**Language transfer:** `L05` in `AP 4.4` compares Java platform and virtual threads.

---

## Phase AP 2 - Correct Composition and Concurrency Safety

### AP 2.1 - Task Lifetime and Ownership

**Core outcome:** Assign an owner to every task and make task completion observable.

**Topics**

- Start, create, spawn, schedule, join, detach, and forget
- Fire-and-forget as an explicit policy, not an accident
- Parent/child relationships
- Unobserved errors
- Background work at shutdown
- Task handles

**Lab:** `task_lifecycle.py`

Count live tasks from creation to completion, error, and cancellation.

**Practice:** E56, B02

---

### AP 2.2 - Fan-Out, Fan-In, and Dependency Graphs

**Core outcome:** Compose several operations with deliberate completion semantics.

**Topics**

- Concurrent fan-out
- Join, gather, and collect-all
- Fail-fast vs all-settled
- Whether a failure stops the siblings: Python's `asyncio.gather` reports the first error but leaves the other tasks running, while a `TaskGroup` cancels them
- First result and racing fallbacks
- Partial results
- Dependency order
- Bounded fan-out

**Lab:** `fanout_contracts.py`

Call the same five dependencies under all-results, fail-fast, first-success, and partial-results policies.

**Practice:** E18, E19, E20, E45, E57, A01

---

### AP 2.3 - Deadlines, Timeouts, and Cancellation

**Core outcome:** Distinguish giving up waiting from actually stopping the underlying operation.

**Topics**

- Absolute deadline vs relative timeout
- Cancellation request vs acknowledgement
- Cooperative cancellation
- Cancellation checkpoints
- Side effects before and after cancellation
- Propagating cancellation to children
- Shielding a cleanup operation

**Lab:** `timeout_is_not_cancellation.py`

An underlying order side effect completes after the caller times out. A second implementation waits for cancellation acknowledgement. A third column uses real Python: `asyncio.timeout()` around `asyncio.to_thread()` stops the caller's wait, but the thread still records the charge ([observed on this host](#local-observations-behind-these-rules)).

**Practice:** E49, E50, E51, B06, A03

---

### AP 2.4 - Errors, Partial Failure, and Cleanup

**Core outcome:** Produce a clear result contract when some async branches fail.

**Topics**

- Exception vs result object
- Fail-fast vs collect-all
- Error causes and context
- Secondary failures during cleanup
- `finally`-style guaranteed cleanup
- Resource acquisition/release symmetry
- Suppression and error aggregation

**Lab:** `partial_failure_cleanup.py`

One branch fails, one succeeds, and one is slow; learners compare leak, fail-fast, and structured-cleanup versions.

**Practice:** E52, E55, E58, B15, B16, A05

---

### AP 2.5 - Shared State, Races, and Synchronization

**Core outcome:** Protect an invariant, not merely a variable.

**Topics**

- Race condition
- Lost update
- Check-then-act across a suspension point: tasks on one event-loop thread can still oversell when each checks stock, awaits, and then decrements
- Atomic operation
- Critical section
- Mutex
- Read/write lock
- Semaphore
- Condition variable
- Barrier
- Memory visibility

**Lab:** `race_and_invariant.py`

Compare no lock, a mutex, a semaphore, and single-owner message passing for an inventory counter, first across threads and then between tasks on one event loop with an `await` between the check and the update.

**Practice:** E37, E38, E39, E42, E43, E44, B05, A12

---

### AP 2.6 - Deadlock, Livelock, Starvation, and Fairness

**Core outcome:** Diagnose lack of progress from evidence rather than guessing "thread problem."

**Topics**

- Circular wait
- Hold and wait
- Resource-order cycle
- Livelock
- Starvation
- Priority inversion
- Fairness policy
- Backoff and jitter

**Lab:** `progress_failures.py`

Reproduce a deterministic two-lock deadlock and a livelock; then fix both with a different rule.

**Practice:** E40, E41, E47, E81, B09, B10, B11, B12

---

### AP 2.7 - Bounded Buffers and Backpressure

**Core outcome:** Keep unfinished work bounded and make overload behavior explicit.

**Topics**

- Capacity
- Producer vs consumer rate
- Block, reject, drop, coalesce, or spill
- Queue wait and memory growth
- End-to-end backpressure
- Admission control
- Concurrency limit vs rate limit: work in flight vs requests per second (main lesson [3.3](../03-Distributed-Building-Blocks/3.3-rate-limiting.md) teaches rate limits)

Bulkheads and service-level load shedding are in optional `AP 3.3`.

**Lab:** `bounded_pipeline.py`

Compare an unbounded queue, a rejecting queue, and a backpressured producer. The unbounded queue's growth is counted, not allowed to exhaust memory.

**Practice:** E61, E62, E64, E69, E95, B19, A02, A04

---

### AP 2.8 - Retries, Idempotency, and Repeated Effects

**Core outcome:** Avoid turning uncertain completion into duplicate side effects.

**Scope:** Main lessons [3.4](../03-Distributed-Building-Blocks/3.4-queues-and-repeated-delivery.md) and [4.1](../04-Distributed-Systems-Internals/4.1-partial-failures.md) already teach repeated delivery and unknown outcomes between services. This lesson recaps them briefly and stays inside one process: a retry started after a local timeout, a retry budget that must fit within the caller's deadline, and a retry loop that stops when its task is cancelled.

**Topics**

- Timeout vs failure
- Unknown completion
- Retry budget
- Exponential backoff and jitter
- Idempotency key
- Duplicate suppression
- Cancellation of retry sequences

**Lab:** `retry_duplicate_effects.py`

An operation changes state and loses its result. The lab shows duplicate effects with naive retry and deduplicates them with a stable key.

**Practice:** E21, E59, E60, B17, B18, A06, A10

---

### AP 2.9 - Structured Concurrency

**Core outcome:** Make task subgraphs obey a clear scope, cancellation, and completion rule.

**Topics**

- Lexical task scope
- Parent cannot finish while owned children remain
- Sibling cancellation on failure
- No detached orphan by default
- Scope cancellation reason
- Combining structured scopes with external resources
- When detached work is actually required

**Lab:** `structured_order_enrichment.py`

An order request starts three child lookups. Cancel the request and verify child cleanup, or make one lookup fail and verify sibling cancellation.

**Practice:** E53, E54, E93, B21, B22

---

## Phase AP 3 - Performance, Operations, and Debugging

### AP 3.1 - Event-Loop Blocking and Offloading

**Core outcome:** Detect and remove work that prevents ready tasks from running.

**Topics**

- Event-loop turn length
- Blocking I/O in async code
- CPU work on the loop
- Offloading to a pool
- Pool saturation
- Hybrid pipeline design
- Coordinating cancellation across offloaded work

**Lab:** `event_loop_lag.py`

Measure the virtual and local loop lag caused by one blocking call, then offload it to a bounded worker pool.

**Practice:** E31, E32, E79

---

### AP 3.2 - Scheduling, Throughput, Latency, and Fairness

**Core outcome:** Optimize the right objective without hiding tail latency or starvation.

**Topics**

- Throughput
- Service time
- Queue time
- Tail latency
- Cooperative fairness
- Worker saturation
- Batch throughput vs request latency
- Little's Law
- Amdahl's-Law boundary
- Benchmark validity: timer resolution, setup inside the timed region, warm-up, and sample count (see the [Windows timer observation](#local-observations-behind-these-rules))

**Lab:** `scheduler_fairness.py`

Compare FIFO, round robin, shortest-job-first, and priority with one bounded workload.

**Practice:** E70, E76, E77, E78, E82, B23

---

### AP 3.3 - Overload, Admission Control, and Graceful Degradation (Optional)

**Core outcome:** Refuse or reduce work before a system becomes unable to finish useful work.

**Prerequisite:** `AP 2.7` and `AP 3.2`; the test item `E89` assumes `AP 3.5`. Main lesson [3.3](../03-Distributed-Building-Blocks/3.3-rate-limiting.md) covers the rate-limit side.

**Topics**

- Accepted vs active vs completed work
- Admission vs completion
- Queue limits
- Load shedding
- Bulkhead isolation
- Circuit breaker at the call boundary
- Adaptive concurrency limits
- Degraded response

**Lab:** `overload_control.py`

Replay a burst and compare no limit, queue-all, reject, and serve-degraded policies.

**Practice:** E71, E72, E75, E89, E99, A07

---

### AP 3.4 - Async Observability

**Core outcome:** Reconstruct an operation's timeline across tasks, workers, and waits.

**Topics**

- Correlation and operation IDs
- Task IDs
- Start, yield, resume, complete, fail, and cancel events
- Queue depth
- Active concurrency
- Event-loop lag
- Deadline remaining
- Cause-aware errors
- Sampling for concurrency-heavy systems
- Inspecting a live Python process: Python 3.14's `python -m asyncio ps PID` and `pstree PID` list its tasks and what each one awaits (optional, because attaching to another process may need extra OS permission)

**Lab:** `async_trace_log.py`

The learner adds structured events to a race, timeout, and retry trace, then diagnoses the failure without timing guesses.

**Practice:** E80, E83

---

### AP 3.5 - Deterministic Testing and Fault Injection

**Core outcome:** Reproduce a concurrency bug by controlling the schedule rather than hoping to trigger a race.

**Topics**

- Virtual clocks, including the test clocks that runtimes provide (each language chapter names its own)
- Explicit yield points
- Scripted schedulers
- Fault injection
- Repeatable interleavings
- Stress tests as follow-up, not the first diagnosis
- Invariants and happens-before assertions

**Lab:** `deterministic_schedule_test.py`

Run a test against two scripted task schedules that each satisfy the same public API.

**Practice:** E85, E86, E87, E88, E90, E91, B13, B14, B24

---

### AP 3.6 - Shutdown, Resource Lifetime, and Leak Prevention

**Core outcome:** Stop an async program without abandoning accepted work, leaks, or frozen shutdown.

**Topics**

- Stop accepting
- Drain or cancel
- Deadline for shutdown
- Close producers before consumers
- Join owned work
- Close sockets/files/connections
- Flush logs and metrics
- Reject new work during draining
- Work that cannot be cancelled: `asyncio.run()` waits up to 300 seconds for the default thread pool before it returns, so a stuck `to_thread()` call delays exit
- Stop requests on Windows: `loop.add_signal_handler()` is unavailable, so labs model a stop request as an in-process event

**Lab:** `graceful_shutdown.py`

Simulate a worker service that receives a stop request with queued, active, and cancelled work.

**Practice:** E84, E92, B07, B20, A11

---

### AP 3.7 - Production Pattern Catalog (Optional)

**Core outcome:** Recognize a recurring async problem and combine no more mechanisms than the contract needs.

**Prerequisite:** Milestone B; best after `AP 3.6`, because the catalog combines patterns from both phases.

**Patterns**

- Worker pool
- Pipeline
- Bulkhead
- Bounded queue
- Batching
- Debounce and throttle
- Single-flight/coalescing
- Request hedge
- Timeout budget
- Retry with jitter
- Circuit breaker
- Async cache stampede protection
- Graceful drain

Single-flight and stampede protection build on main lesson [3.2](../03-Distributed-Building-Blocks/3.2-caching.md).

**Lab:** `pattern_selection_board.py`

Learners score each pattern on throughput, tail latency, failure semantics, resource cost, and operational complexity.

**Practice:** E65, E66, E67, E68, A08

---

## 7. Language-Specific Path

Language syntax is taught **after** the learner can predict the mechanism in pseudocode and a timeline.

Python remains the repository's reference lab language because the workspace already uses Python, Rich, a service-free setup, and deterministic models. Other language chapters teach transferable mappings rather than pretending that all runtimes have identical semantics.

**Toolchains.** The core path needs only Python. Every other chapter needs its own toolchain, which may be missing or not allowed on a managed machine. Run the [toolchain preflight](#toolchain-preflight-for-language-chapters) first, and ask before installing anything. Without a toolchain, a chapter can still be completed by reasoning: predict a program's output or trace from a saved run, then explain the semantic difference.

**Version-sensitive facts.** Runtime behavior changes between releases. Each chapter names the version it was checked against, and its facts are rechecked before the chapter is built.

**Second language:** Java (`AP 4.4`), chosen on 2026-12-16. `AP 4.2`, `AP 4.3`, `AP 4.5`, and `AP 4.6` are now optional, like `AP 4.7` and `AP 4.8`. Optional `AP 1.10` (virtual threads) pairs well with the Java chapter.

### AP 4.1 - Python: Coroutines and `asyncio`

**Checked against:** CPython 3.14.6, standard (GIL) build, on Windows 11 (2026-12-16).

**Topics**

- coroutine objects vs tasks: `asyncio.create_task()` schedules a task to start on a later loop turn, and `asyncio.eager_task_factory` (3.12+) runs it at once until its first suspension
- the event loop on each host: `ProactorEventLoop` on Windows and a selector loop on macOS
- `Task`, `Future`, `gather`, `wait`, `TaskGroup`, and `asyncio.timeout()`: after the first error, `gather` leaves the other tasks running and a `TaskGroup` cancels them; `wait(timeout=...)` returns without cancelling anything
- semaphores and bounded concurrency
- `asyncio.Queue(maxsize=...)` as a bounded channel
- cancellation: `CancelledError` derives from `BaseException`, so `except Exception` does not catch it; `Task.uncancel()`; `asyncio.shield()`
- `asyncio.to_thread()` and executors: thread work cannot be cancelled, and `asyncio.run()` waits up to 300 seconds for the default executor's threads before returning
- CPU work: process pools under the `spawn` start method; optional comparisons with `InterpreterPoolExecutor` (3.14) and the free-threaded build, never assumed to be installed
- async iterators and context managers
- blocking detection: debug mode (`asyncio.run(main(), debug=True)` or `PYTHONASYNCIODEBUG=1`) logs callbacks that run longer than `loop.slow_callback_duration` (100 ms by default)
- `anyio`/Trio as an optional API model, not a replacement for understanding the mechanism; neither is in `requirements.txt`, so using one needs the learner's approval

**Required contrast labs** (reuse before building new ones)

- serial loop, bounded task fan-out, and thread pool: main lesson 1.2's [order_waits.py](../01-OS-And-Networking-Foundations/labs/order_waits.py);
- timeout without underlying cancellation vs cancelled task subtree: the real-Python column of `timeout_is_not_cancellation.py` (`AP 2.3`);
- `gather` failure policy vs `TaskGroup`: an extra column in `structured_order_enrichment.py` (`AP 2.9`);
- CPU loop on the event loop vs offloaded bounded work: `event_loop_lag.py` (`AP 3.1`).

**Practice:** A09

---

### AP 4.2 - JavaScript/TypeScript: Promises and the Event Loop (Optional)

**Topics**

- call stack, task queue, and microtask queue
- Promise state and chaining
- `async/await` as Promise control flow: an `async` function runs synchronously until its first `await`, and each `await` resumes through the microtask queue
- thrown exception vs rejected Promise
- unhandled rejection
- timers and I/O callbacks
- microtask starvation
- `AbortController`: a Promise cannot be cancelled; an abort signal is a separate protocol that each API chooses to honor
- `Promise.all`, `allSettled`, `race`, and `any`
- Node worker threads / Web Workers
- async iterators and streams

**Required exercises**

- predict log order across stack, microtasks, and tasks;
- cancel a fetch-like operation using a signal;
- show why an `async` CPU loop still blocks the event loop;
- implement bounded Promise concurrency.

**Drills:** L01, L07

---

### AP 4.3 - Go: Goroutines, Channels, and Context (Optional)

**Topics**

- goroutine creation
- channel send/receive
- buffered and unbuffered channels
- `select`
- `WaitGroup`
- `errgroup` (`golang.org/x/sync/errgroup`, outside the standard library) with `SetLimit`, the common structured-concurrency idiom
- mutex vs channel ownership
- worker pools
- cancellation and deadlines through context; nothing can stop a goroutine from outside, so cancellation is always cooperative
- runtime scheduling
- goroutine leaks
- panic and recovery boundaries
- virtual-time tests with `testing/synctest`

**Required exercises**

- translate a bounded pipeline;
- use `select` for cancellation while waiting;
- detect a goroutine blocked sending on a forgotten channel;
- choose mutex ownership vs channel ownership for one counter.

**Drills:** L02, L08

---

### AP 4.4 - Java: Executors, Futures, and Virtual Threads (Chosen Second Language)

**Checked against:** JDK 25.0.3 LTS (Temurin) on Windows 11, using throwaway programs on 2026-12-16. The `CompletableFuture`, `StructuredTaskScope`, virtual-thread, and `assert` facts below were observed there, not only read ([observations](#local-observations-behind-these-rules)).

**Lab conventions**

- Each lab is one compact source file with an instance `void main()`, run directly with `java -ea Lab.java`: no build tool, no third-party library, and plain-text tables instead of Rich.
- `-ea` matters: without it, Java skips `assert` statements, so a failed check still exits 0. A lab that might run without the flag throws `AssertionError` explicitly.
- Preview APIs such as `StructuredTaskScope` need `java --enable-preview --source 25 -ea Lab.java`; without those flags the file does not compile.
- Labs live in `04-Language-Implementations/labs/` and reuse the order workloads of the Python labs they translate.

**Topics**

- executor lifecycle and thread pools; `ExecutorService` is `AutoCloseable`, and `close()` waits for submitted tasks
- `Future`, `CompletionStage`, and `CompletableFuture`; `CompletableFuture.cancel(true)` and `orTimeout()` complete the future without interrupting the work behind it
- chained completions
- async exception policies
- thread interruption
- synchronization primitives
- structured concurrency: `StructuredTaskScope` is still a preview API in JDK 25 (JEP 505) and needs `--enable-preview`; `ScopedValue` is final (JEP 506)
- virtual threads as a blocking-friendly logical unit; since JDK 24 (JEP 491), `synchronized` no longer pins them, but native calls still can
- reactive APIs as a comparison, not a required default

**Required exercises**

- implement bounded fan-out with `ExecutorService`;
- translate Promise-style aggregation into completion stages;
- compare platform-thread pool saturation with a virtual-thread model;
- add cancellation and executor shutdown;
- show that `orTimeout()` and `cancel(true)` complete the future while the running task still records its charge: the Java version of the `AP 2.3` real-Python column.

**Drills:** L05

---

### AP 4.5 - C#: `Task`, `ValueTask`, and Synchronization Context (Optional)

**Topics**

- hot task creation
- `Task` and `ValueTask`
- `Task.WhenAll`, `WhenAny`
- state-machine transformation
- `CancellationToken`
- synchronization context and continuation capture
- `ConfigureAwait` where relevant
- channels and bounded queues (`System.Threading.Channels`), and `Parallel.ForEachAsync` for bounded concurrency
- blocking on `.Result` or `.Wait` as a deadlock risk
- `IAsyncEnumerable`
- `TimeProvider` (.NET 8+) with a fake provider for virtual-time tests

**Required exercises**

- remove sync-over-async;
- show cancellation token propagation;
- implement bounded concurrency;
- compare continuation scheduling with and without a context.

**Drills:** L06

---

### AP 4.6 - Rust: Futures, Runtimes, Cancellation, and Ownership (Optional)

**Topics**

- a `Future` is polled to readiness
- `Poll`, `Waker`, and runtime responsibility
- async function laziness
- spawning and join handles
- `Send` and task-local ownership
- cancellation by dropping a future; spawned-task cancellation depends on the runtime and abort handle, and dropping a join handle may detach work
- channels and `select`; cancellation safety: a branch that loses a `select!` is dropped at its current `await`, which can discard partly received data
- Tokio's `JoinSet`, which aborts its tasks when dropped, and `tokio::time::pause()` for virtual-time tests
- mutexes across suspension
- blocking code and runtime worker starvation
- async iterators/streams as an extension

**Required exercises**

- trace polling and wakeups;
- show a task that is dropped before a side effect completes;
- implement a bounded channel pipeline;
- explain why moving a non-`Send` value into a spawned task fails.

**Drills:** L04, L10

---

### AP 4.7 - C++ and Runtime Choices (Optional)

**Topics**

- thread pools and `std::future`
- platform event APIs and dedicated runtimes
- executor-style designs
- coroutine frames and promise types
- cancellation and structured ownership as library policies
- why code-level syntax is insufficient to choose a runtime

This chapter is optional until the learner needs C++-specific transfer. It teaches why "C++ coroutines" does not imply one universal scheduler or cancellation model.

---

### AP 4.8 - Cross-Language Equivalence and Differences (Optional)

**Core outcome:** Translate the mechanism while preserving the contract.

| Concept | Python | JavaScript/TypeScript | Go | Java | C# | Rust |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Start concurrent work | task creation | Promise/task starts according to API | goroutine | executor submission / virtual thread | task method call or task run | spawn runtime task |
| Completion handle | `Task`/`Future` | Promise | channel/wait group | `Future`/completion stage | `Task` | join handle / future |
| Cancellation | task cancellation | abort signal is API-specific | context/channel | interrupt is cooperative | cancellation token is cooperative | dropping a future; runtime-specific task abort otherwise |
| Bounded queue | asyncio queue/semaphore | explicit buffer / stream control | channel capacity | blocking queue/semaphore | channels/semaphore | bounded async channel |
| Shared state | locks around critical state | safe within one synchronous run; races still occur across `await`, and workers share only messages or a `SharedArrayBuffer` | mutex or channel ownership | locks/atomics/executors | locks/concurrent collections | ownership + mutex/channel |
| CPU offload | process pool; threads help only for code that releases the GIL or on the free-threaded build | worker thread/process | goroutines already run on up to `GOMAXPROCS` cores; more goroutines cannot add cores | executor/parallel work | thread pool/Task.Run where appropriate | blocking pool/threads |

The lesson will emphasize that the table is a starting point, not proof that semantics are interchangeable.

**Drills:** L03, L09, L11, L12

---

## 8. Cross-Language Transfer Drills

Each drill's home chapter lists it on a **Drills** line in [Section 7](#7-language-specific-path). A drill that names a language the learner has not chosen is optional. With Java chosen, `L05` is in scope, and optional `L11` and `L12` can pair Python with Java.

| ID | Translation drill | Evidence required |
| :--- | :--- | :--- |
| L01 | Implement one I/O fan-out with Python and JavaScript | Same task count, bound, and completion policy |
| L02 | Implement one bounded worker queue with Python and Go | Same admitted/active/completed counts |
| L03 | Implement deadline propagation in Python, Go, and C# | Same wall/virtual deadline and cancellation contract |
| L04 | Translate a Promise chain into Rust futures | Explicit poll/wake explanation |
| L05 | Compare Java platform threads and virtual threads | State which waits are overlapped and where resources remain bounded |
| L06 | Compare Python `TaskGroup` style with explicit C# `Task.WhenAll` scope and ownership | Parent completion and child failure contract |
| L07 | Model JavaScript microtask starvation in a virtual scheduler | Show the ready queues that are never drained fairly |
| L08 | Explain Go channel close/range in a Future/Promise vocabulary | Name differences instead of forcing exact equivalence |
| L09 | Translate one C# `CancellationToken` flow to Python and Rust | Say what operation can actually stop |
| L10 | Compare ownership in Rust with mutex ownership in Java or Go | No moved reference or lock-across-wait mistake |
| L11 | Build an async sequence in two languages | Demand, terminal event, and cancellation |
| L12 | Write one postmortem that holds for every runtime the learner studied | Runtime details may explain the bug, but the contract must be language-neutral |

---

## 9. Planned Lab Catalog

Each lab must compare at least two approaches unless the lesson is a one-mechanism implementation lab where the contrast is built into two faulty/correct variants.

| Lab | Compared approaches | Main evidence |
| :--- | :--- | :--- |
| `operation_timeline.py` | Call/wait/resume vs eager sequence | State trace and completion time |
| `concurrency_vs_parallelism.py` | Serial, concurrent, parallel | Timeline and work units |
| `workload_shapes.py` | CPU-dominant vs I/O-dominant | Service, wait, and queue breakdown |
| `manual_coroutine_state_machine.py` | Pseudocode coroutine vs explicit states | Continuation points |
| `critical_path_and_queue.py` | Independent vs dependent fan-out | Critical path and queue length |
| `callback_orders.py` | Nested vs named vs future-like callbacks | Error and callback count |
| `future_state_machine.py` | Polling vs registered completion | Future transitions |
| `coroutine_scheduler.py` | Callback, future, coroutine | Identical completion order |
| `thread_pool_limits.py` | 1, 4, and unbounded (counted or capped) workers | Active count, finish count, queue |
| `process_isolation_model.py` | Shared state vs message transfer | Ownership and serialization |
| `tiny_event_loop.py` | Blocking stepper vs readiness scheduler | Loop turns and ready count |
| `channel_pipeline.py` | Shared state vs bounded channels | Queue bound and backpressure |
| `actor_order_state.py` (optional) | Mutex vs single-owner actor | Invariant preservation |
| `reactive_inventory_stream.py` (optional) | Unbounded, dropping, demand-driven | Buffer high-water mark |
| `green_thread_scheduler_model.py` (optional) | Logical tasks vs physical carriers | Runnable, waiting, running counts |
| `task_lifecycle.py` | Owned task vs detached task | Live task count at shutdown |
| `fanout_contracts.py` | All, fail-fast, first-success | Result and cleanup contract |
| `timeout_is_not_cancellation.py` | Stop waiting vs stop operation, plus a real `asyncio.to_thread()` column | Side effects after timeout |
| `partial_failure_cleanup.py` | Leaky vs structured cleanup | Open resources and active tasks |
| `race_and_invariant.py` | No lock, lock, semaphore, single owner; across threads and across one `await` | Counter and invariant checks |
| `progress_failures.py` | Deadlock, livelock, fixed versions | Progress trace |
| `bounded_pipeline.py` | Block, reject, drop | Admitted, completed, dropped |
| `retry_duplicate_effects.py` | Naive retry vs idempotent retry | Logical effect count |
| `structured_order_enrichment.py` | Detached tasks vs task scope | Child count after return/failure |
| `event_loop_lag.py` | Blocking, offloaded, bounded offload | Loop lag |
| `scheduler_fairness.py` | FIFO, round robin, SJF, priority | Throughput and starvation trace |
| `overload_control.py` (optional) | Queue-all, reject, degrade | Completed useful work |
| `async_trace_log.py` | No IDs vs correlated trace | Diagnostic clarity |
| `deterministic_schedule_test.py` | Scripted race schedules | Repeatable failure |
| `graceful_shutdown.py` | Abort vs drain with deadline | Accepted work after stop |
| `pattern_selection_board.py` (optional) | Several bounded patterns | Trade-off matrix |

### Optional capstone support labs

| Lab | Purpose |
| :--- | :--- |
| `virtual_clock.py` | Shared deterministic clock used by exercise harnesses |
| `schedule_trace.py` | Trace task state transitions and interleavings |
| `failure_injector.py` | Delay, fail, lose response, cancel, or duplicate an operation |
| `concurrency_assertions.py` | Assert bounds, cleanup, and parent/task ownership |

These shared lab helpers will be added only after the first few lessons reveal a stable, reusable interface. They live in `05-Capstones/labs/` and are imported only by labs in that folder: Python puts a script's own folder on the import path, so the workspace's labs share modules only within one `labs/` folder (for example, Level 2's `orders_tables.py`). Lesson labs stay self-contained and copy the few lines of clock or trace code they need.

---

## 10. Exercise and Problem Bank

The following is the minimum planned exercise inventory. A "reasoning" item still ends in an explicit artifact: a timeline, invariant, selection table, API contract, or postmortem. A "coding" item has automated acceptance checks when practical.

Each item has one home: a **Practice** line in Section 6, a **Drills** line in Section 7, a capstone's **Warm-up** or **Exercise** line in Section 11, or the [milestone table](#milestones) for mock-interview prompts. A later lesson may revisit an item, but its home does not change.

### Difficulty labels

- **B** - beginner; can be completed after the named foundation lesson
- **I** - intermediate; combines at least two concepts
- **A** - advanced; includes ambiguity, failure, performance, or cross-language transfer

### 10.1 Foundations and Timelines

| ID | Level | Problem | Required output |
| :--- | :--- | :--- | :--- |
| E01 | B | Draw the timeline of an order request that performs lookup, payment wait, and receipt write. | States, waits, and completion points |
| E02 | B | Classify ten statements as blocking, non-blocking, synchronous, asynchronous, concurrent, or parallel. | Classification plus one sentence per borderline case |
| E03 | B | Trace two tasks when one yields twice and the other yields once. | Exact scheduler trace |
| E04 | B | Mark where a caller can move on versus where the side effect has committed. | Annotated operation timeline |
| E05 | B | Create a trace that overlaps waits on one thread. | Concurrent but not parallel trace |
| E06 | B | Create a parallel trace that does not reduce one operation's latency. | Parallel trace plus explanation |
| E07 | B | Build a dependency DAG for retrieving an order, stock, and shipment quote. | DAG and valid topological order |
| E08 | I | Compute the critical path for the same DAG with changed dependency costs. | Critical path and lower bound |
| E09 | B | Predict elapsed batch time for serial, four-concurrent, and four-parallel execution. | Three calculations with assumptions |
| E10 | I | Classify a mixed workload card as wait-, CPU-, or contention-dominated, and choose overlap, more CPU workers, less contention, or a split pipeline. | Choice matrix and rejection of alternatives |
| E11 | I | Rewrite a three-await function into explicit states and continuations. | State machine code or diagram |
| E12 | I | Implement a tiny virtual clock that can schedule timer events and advance to the next event. | Tested clock API |

### 10.2 Callbacks, Futures, and Coroutines

| ID | Level | Problem | Required output |
| :--- | :--- | :--- | :--- |
| E13 | B | Implement a callback-based order lookup with success and error callbacks. | Correct success and failure paths |
| E14 | I | Enforce a once-only completion contract for a faulty callback source. | Duplicate completion ignored or detected |
| E15 | I | Refactor nested callbacks into named continuations without changing behavior. | Same result and clearer control flow |
| E16 | B | Implement a minimal Future with pending, fulfilled, rejected, and cancelled states. | State-transition tests |
| E17 | I | Add chaining and error mapping to the minimal Future. | Correct propagation tests |
| E18 | B | Implement all-results aggregation for five futures. | Order-independent result policy |
| E19 | I | Implement first-success and first-completion policies. | Loser cleanup checks |
| E20 | I | Implement all-settled behavior and return indexed outcomes. | No lost error or result |
| E21 | I | Compose retry and timeout around one future-producing function. | Retry budget, deadline, and duplicate check |
| E22 | B | Translate an `await` function into callback registration and resume state. | Equivalent trace |
| E23 | I | Build an async iterator that emits a page at a time and propagates cancellation. | Page count and cleanup assertion |
| E24 | A | Implement a trampoline for continuation chains that exceed call-stack depth. | No recursion overflow at a fixed input |

### 10.3 Threads, Processes, and Event Loops

| ID | Level | Problem | Required output |
| :--- | :--- | :--- | :--- |
| E25 | B | Build a bounded thread-pool work queue. | Active-thread and queue bounds |
| E26 | I | Add graceful close and drain semantics to the thread pool. | No accepted task lost or started after close |
| E27 | I | Run a CPU-heavy task in a process pool and serialize only the required data. | Isolation and output checks |
| E28 | I | Implement a tiny event loop with ready and timer queues. | Deterministic event order |
| E29 | A | Add simulated I/O readiness registration to the event loop. | Resume only after the registered source is ready |
| E30 | B | Demonstrate a blocking function delaying three ready tasks on one loop. | Event-loop lag trace |
| E31 | I | Offload the blocking function and add a worker-pool limit. | Lower loop lag with bounded active offload |
| E32 | I | Build a hybrid pipeline for CPU parse, network wait, and CPU encode. | Stage ownership and concurrency choices |
| E33 | A | Run one workload with callbacks, futures, coroutines, threads, and channels. | Results plus behavior comparison |
| E34 | I | Build a three-stage bounded channel pipeline. | Producer block or rejection evidence |
| E35 | A | Build an actor that serializes stock updates and handles request/reply messages. | Invariant and shutdown checks |
| E36 | A | Select green threads, threads, processes, or an event loop for five workload cards. | Defensible selection for each card |

### 10.4 Coordination and Shared State

| ID | Level | Problem | Required output |
| :--- | :--- | :--- | :--- |
| E37 | B | Build a shared counter with a deterministic lost update. | Two schedules exposing the race |
| E38 | B | Refactor the counter to preserve an invariant. | Correct result across controlled schedules |
| E39 | I | Protect a compound stock check/update, first between threads and then between tasks on one event loop with an `await` in the middle. | No oversell under scripted interleavings |
| E40 | I | Reproduce a two-lock deadlock with a deterministic schedule. | Blocked task graph |
| E41 | A | Fix the deadlock by resource ordering or ownership redesign. | Progress proof and regression test |
| E42 | I | Use a semaphore to cap concurrent calls to a downstream model. | At most `N` active calls |
| E43 | I | Implement a bounded-buffer condition-variable solution. | No overflow and no lost wakeup |
| E44 | I | Add a barrier to a two-phase order validation pipeline. | No phase-two work before all phase-one branches finish |
| E45 | A | Aggregate fan-out results into a deterministic completion order. | Same output under different arrival orders |
| E46 | A | Refactor shared mutable order state into a single-owner mailbox. | Invariant without external lock |
| E47 | A | Solve a deadlock created by a lock held across an async wait. | Fixed design with no blocking lock held across a suspension point |
| E48 | A | Move work between shared-memory and message-passing designs and compare. | Copy cost, ownership, and failure matrix |

### 10.5 Cancellation, Failure, and Cleanup

| ID | Level | Problem | Required output |
| :--- | :--- | :--- | :--- |
| E49 | B | Add an absolute deadline to one slow operation. | Timeout at the same logical time |
| E50 | I | Show a caller timeout while the underlying operation still performs a side effect. | Evidence for timeout/cancel separation |
| E51 | I | Implement cooperative cancellation checkpoints. | Task stops at a defined checkpoint |
| E52 | I | Add guaranteed cleanup after success, failure, and cancellation. | Resource-count assertions |
| E53 | A | Cancel work while it is waiting for a semaphore. | No permit leak and no accidental start |
| E54 | A | Cancel a parent task with four children and one shielded cleanup. | Exact child and cleanup outcomes |
| E55 | I | Return partial results when some fan-out branches fail. | Per-branch outcomes and global status |
| E56 | A | Detect an orphaned child created with a fire-and-forget operation. | Lifecycle trace and fixed ownership |
| E57 | I | Compare fail-fast and all-settled aggregation. | Result, error, and cancelled-branch counts |
| E58 | A | Handle a primary error plus a cleanup error without losing either cause. | Structured combined error |
| E59 | I | Simulate a lost result after a payment-like side effect and naive retry. | Duplicate logical effect |
| E60 | A | Add stable idempotency keys and cancellation-safe retry. | Exactly one modeled effect |

### 10.6 Backpressure, Queues, and Patterns

| ID | Level | Problem | Required output |
| :--- | :--- | :--- | :--- |
| E61 | B | Implement a bounded queue that blocks producers. | Max queue depth never exceeded |
| E62 | I | Compare block, reject, drop-oldest, and coalesce policies. | Policy table and outcome counts |
| E63 | B | Build a producer/consumer worker pool. | Correct admitted/completed balance |
| E64 | I | Add a concurrency limit without limiting queued task count. | Separate queued and active metrics |
| E65 | I | Implement single-flight for concurrent requests for the same order. | One source call for one key |
| E66 | I | Implement debounce for a search box. | Only the final stable input runs |
| E67 | I | Implement throttle for metrics submission. | At most one accepted burst per interval |
| E68 | I | Batch small writes until size or timeout threshold. | Batch size and flush reason |
| E69 | A | Build a three-stage pipeline and locate the constraining stage. | Per-stage active and queue metrics |
| E70 | A | Demonstrate head-of-line blocking and add independent lanes. | Latency distribution and ordering trade-off |
| E71 | A | Add a bulkhead so one slow dependency does not exhaust every worker. | Compartment utilization |
| E72 | A | Build a circuit-breaker state machine without hiding errors from a caller. | Closed/open/half-open trace |

### 10.7 Performance, Overload, and Observability

| ID | Level | Problem | Required output |
| :--- | :--- | :--- | :--- |
| E73 | B | Use Little's Law on a stable queue and verify units. | Calculation with `items`, `items/time`, and `time` |
| E74 | B | Compare service time, queue time, and end-to-end latency. | Segmented request timeline |
| E75 | I | Add adaptive concurrency that decreases after overload. | Stable and unstable variants |
| E76 | I | Measure p50, p95, and p99 from a fixed deterministic workload. | Percentile calculation and sample count |
| E77 | I | Show why equal throughput can hide different tail latency. | Same throughput, different latency table |
| E78 | A | Design a fair benchmark for serial, threads, and async code. | Fixed inputs, warm-up, timer boundaries, and validity checks |
| E79 | I | Measure CPU blocking by event-loop lag rather than only request throughput. | Loop-lag series |
| E80 | I | Instrument task creation, start, wait, resume, completion, and cancellation. | Correlated trace |
| E81 | A | Diagnose starvation in a scheduler that always favors short tasks. | Long-task wait trace |
| E82 | A | Compare FIFO, round robin, priority, and shortest-job-first fairness. | Policy matrix |
| E83 | A | Diagnose event-loop lag from a trace containing timers and blocking CPU code. | Root-cause explanation |
| E84 | A | Detect retained tasks, pending timers, and an unclosed resource in a shutdown test. | Leak report |

### 10.8 Testing, Debugging, and Refactoring

| ID | Level | Problem | Required output |
| :--- | :--- | :--- | :--- |
| E85 | B | Turn a flaky race into two explicit schedules. | Reproducible failing tests |
| E86 | I | Add failpoints for delay, error, lost reply, cancellation, and duplicate completion. | Fault-injection harness |
| E87 | A | Enumerate the legal interleavings of two small operations. | Schedule set and invariant result |
| E88 | I | Test that cancellation cleans up only owned child work. | Passing cleanup tests |
| E89 | A | Test overload policy during a burst and during recovery. | Transition assertions |
| E90 | I | Convert a sleep-based flaky test to a virtual-clock test. | Same semantic scenario, deterministic result |
| E91 | A | Refactor an async orchestrator so each collaborator is replaceable in tests. | Contract tests and no timing sleeps |
| E92 | I | Implement graceful shutdown for accepted, queued, running, and new work. | Stop-state matrix |

### 10.9 Architecture, Interview, and Capstone Problems

| ID | Level | Problem | Required output |
| :--- | :--- | :--- | :--- |
| E93 | A | Design an async API for batch order enrichment. | Completion, cancellation, error, and backpressure contract |
| E94 | I | Aggregate catalog, stock, price, and delivery calls for one order. | Concurrency-safe DAG and deadline budget |
| E95 | I | Build an HTTP-client model with both a shared in-flight limit and a requests-per-second limit, and show a workload that each limit alone fails to protect. | Per-limit trace with neither bound exceeded |
| E96 | A | Model chat presence and message delivery with out-of-order completions. | Ordering policy and state transition rules |
| E97 | A | Build a file pipeline: read, transform CPU work, validate I/O, then write. | Hybrid execution and bounded memory |
| E98 | A | Design resumable upload progress with pause, resume, and cancellation. | State machine and resource ownership |
| E99 | A | Build a polite crawler scheduler with per-host limits and a global limit. | No global or host bound exceeded |
| E100 | A | Build the resilient order fulfillment coordinator capstone. | See capstone acceptance criteria below |

### Additional bug hunts

The following drills can be generated as mutations of earlier labs:

| ID | Level | Fault to find |
| :--- | :--- | :--- |
| B01 | B | A function is declared `async` but never reaches an asynchronous operation |
| B02 | B | A created task is never awaited or observed |
| B03 | I | A callback can be invoked twice |
| B04 | I | An error callback throws before completion state is updated |
| B05 | I | A semaphore is acquired but not released after an exception |
| B06 | A | A timeout stops waiting but leaves a child alive |
| B07 | A | Cancellation runs cleanup after the owner has closed its resource |
| B08 | A | A process worker receives an uncopyable or unsafe shared object |
| B09 | I | Two locks are acquired in opposite order |
| B10 | I | Retry loops can never yield and therefore never back off |
| B11 | A | A fairness queue always lets a hot key jump the line |
| B12 | A | A priority queue starves low-priority but necessary maintenance |
| B13 | I | A test passes only because `sleep` leaves enough time |
| B14 | A | A test leaks a scheduled timer into the next case |
| B15 | I | One child failure leaves a sibling running |
| B16 | I | A cleanup exception hides the original operation error |
| B17 | A | A broad error handler treats cancellation as an ordinary failure and retries it |
| B18 | A | Retry duplicates an operation after an uncertain completion |
| B19 | A | A bounded queue is bypassed by a second admission path |
| B20 | I | A shutdown path accepts a new task while draining |
| B21 | A | A structured-concurrency scope blocks forever on detached work |
| B22 | A | A child accidentally inherits a deadline after its parent request ended |
| B23 | I | A benchmark includes task creation in one approach but not another |
| B24 | A | A "fixed" cancellation bug is only hidden by a longer timeout |

### Architecture and interview drill set

Every architecture drill requires five headings:

1. the work and dependency graph;
2. what is concurrent and what is parallel;
3. the bounds and overload policy;
4. the failure, timeout, retry, and cancellation contract;
5. what evidence would disprove the proposed design.

| ID | Scenario |
| :--- | :--- |
| A01 | Enrich 50 orders without overwhelming the inventory API |
| A02 | Parse 1 GB of files while keeping memory bounded |
| A03 | Build search suggestions with stale-request cancellation |
| A04 | Accept a burst of uploads with a bounded end-to-end pipeline |
| A05 | Degrade an order response when a recommendation dependency is slow |
| A06 | Use a hedge request without duplicating a non-idempotent write |
| A07 | Design a bulkhead for order creation, lookup, and notifications |
| A08 | Add async caching with single-flight refresh |
| A09 | Decide whether a Python service should use tasks, threads, processes, or a hybrid |
| A10 | Retry an uncertain payment-like operation without claiming exactly once |
| A11 | Stop a service that has queued, active, and delayed retry work |
| A12 | Choose between a shared-state mutex and an actor for one consistency boundary |

### Mock interview set

Use these as recall prompts with `/review-drill`, three at a time; each prompt's milestone is in the [milestone table](#milestones).

| ID | Prompt focus |
| :--- | :--- |
| M01 | Why did an `async` rewrite make tail latency worse? |
| M02 | Is more concurrency always more throughput? |
| M03 | Why did doubling workers not change batch completion time? |
| M04 | What happens when a task times out? |
| M05 | When do you use a thread instead of a coroutine? |
| M06 | How can one slow consumer exhaust memory? |
| M07 | How do you test a race deterministically? |
| M08 | Why can a request with a 100 ms timeout still cause a side effect later? |
| M09 | How do you compare two async designs fairly? |
| M10 | When is shared memory simpler than a queue? |
| M11 | How do you cancel 100 child tasks while preserving cleanup? |
| M12 | What is graceful shutdown allowed to leave incomplete? |

---

## 11. Capstones

Capstone 4 is the required capstone (decided 2026-12-16); the other three are optional, and all four use only core lessons. Defend it in a `/boss-fight` session. A **Warm-up** exercise is optional practice for its capstone, and `E94`, Capstone 3's warm-up, is a good rehearsal for Capstone 4.

### Capstone 1 - Async Timeline Debugger

Build a service-free trace engine that:

- creates tasks;
- schedules timers, ready tasks, and I/O readiness;
- records start, wait, resume, cancel, fail, and completion;
- enforces active-task and queue bounds;
- renders a Mermaid-compatible timeline;
- reproduces the same trace from the same input.

**Why it matters:** The learner demonstrates that async is a scheduling model, not a syntax feature.

**Builds on:** `AP 0.4`, `AP 0.5`, `AP 1.6`, and `AP 3.4`, reusing the learner's solutions to `E12`, `E28`, and `E29`.

---

### Capstone 2 - Bounded Event Pipeline

Build a producer, validator, enricher, and output pipeline for orders.

Requirements:

- bounded queue and configurable in-flight limits;
- slow-stage backpressure;
- one cancellation path for the entire pipeline;
- partial-failure evidence;
- no task or resource leaks;
- graceful drain with a deadline;
- deterministic and local stress modes.

**Warm-up:** E97

---

### Capstone 3 - Async Order Aggregator

For each order, call simulated:

- identity;
- inventory;
- catalog;
- shipment estimate.

Requirements:

- dependency DAG;
- one overall deadline;
- independent child deadlines where justified;
- fail-fast or partial response selected explicitly;
- retry only for retryable uncertain reads;
- a fallback for the optional recommendation;
- correlation IDs and event trace;
- cancellation and resource-cleanup tests.

**Warm-up:** E94

---

### Capstone 4 - Resilient Order Fulfillment Coordinator

This is the boss fight.

Requirements:

- at most `N` active downstream operations;
- at most `Q` queued operations per stage;
- a deterministic side effect with duplicate delivery;
- idempotency for a retried create;
- end-to-end deadline budget;
- structured cancellation of owned work;
- backpressure or rejection policy;
- graceful shutdown state machine;
- failure injection;
- a trace that distinguishes queue wait, service wait, timeout, completion, and side effect;
- a comparison against a deliberately broken baseline;
- an architecture note defending the concurrency choices.

The deterministic version is required. After it passes, an optional loopback HTTP version can use the Core profile packages already in `requirements.txt`; it is not a completion gate.

**Exercise:** E100 (this capstone)

E100 passes only if:

1. the modeled invariant survives all scripted schedules;
2. admitted and active work never exceed configured bounds;
3. parent completion cannot hide owned live work;
4. cancellation and timeout tests do not pass by merely sleeping longer;
5. the final retry produces one modeled external effect;
6. shutdown behavior is proven for queued, active, and new work;
7. the learner explains which result is an implementation observation and which is only a model.

---

## 12. Core Misconceptions to Test Repeatedly

| Misconception | Counterexercise |
| :--- | :--- |
| `async` automatically means parallel | AP 0.2 + E05, E06 |
| `await` always yields to another task | AP 1.3 + E22, B01; in Python, awaiting a coroutine that never suspends does not yield, while every JavaScript `await` resumes through the microtask queue (AP 4.2) |
| One task has one thread dedicated to it | AP 0.4 and AP 1.6 |
| A Promise/Future performs the operation by itself | AP 1.2 |
| Code on one event-loop thread cannot race | AP 2.5 + E39 |
| A timeout stops the remote operation | AP 2.3 + E50 |
| A timeout around thread work stops the thread | AP 2.3 real-Python column |
| A cancelled task has already cleaned up | AP 2.4 + E52; AP 2.9 + E53, E54 |
| A failed branch stops its siblings | AP 2.2 (`gather`) + B15 |
| A semaphore limits how many tasks exist | E42 and E64 |
| A thread pool removes the need for backpressure | E62 and E69 |
| A mutex across an await is safe by default | E47 |
| Channel usage removes deadlock risk automatically | AP 1.7 (forgotten receiver) + E34 |
| Go goroutines make unlimited concurrency free | AP 1.7, AP 2.7, L02 |
| Virtual threads remove downstream resource limits | AP 1.10 (optional) + L05 |
| Retry is safe for every operation | AP 2.8 + E59, E60 |
| More tasks improve throughput | AP 2.7 + AP 3.2 |
| `p50` plus average latency explains an outage | AP 3.2 + E76, E77 |
| A slower async timing proves async overhead | AP 3.2 + B23 and the [Windows timer observation](#local-observations-behind-these-rules) |
| Catching all exceptions should include cancellation | B17; in Python, `except Exception` does not catch `CancelledError`, but a bare `except:` does |
| A passing stress test proves a race is fixed | AP 3.5 + B24 and deterministic schedules |

---

## 13. Assessment and Completion Rules

### Lesson completion

A lesson is complete when the learner demonstrates its core outcome by answering the saved challenge, in their own words. The prediction before the lab is part of teaching, not a separate gate. If a key misconception remains, the lesson stays **Awaiting answer** with one new follow-up question, as [AGENTS.md](../AGENTS.md) describes.

Watching code run or adding a note is not completion.

### Track completion

Track completion requires:

- the 26 core lessons in Milestones A-C, or substitutions the learner approves;
- the Python chapter (`AP 4.1`) and the Java chapter (`AP 4.4`);
- at least 36 practice items from [Section 10](#10-exercise-and-problem-bank), including:
  - 8 foundation/timeline exercises (10.1);
  - 8 mechanism, composition, and correctness exercises (10.2-10.4), with at least two from each of those three sections;
  - 6 cancellation/error exercises (10.5);
  - 6 backpressure/performance exercises (10.6-10.7);
  - 4 testing/debugging items (10.8 or bug hunts);
  - 4 architecture items (10.9 or architecture drills);
- Capstone 4, defended in a `/boss-fight` session.

Optional lessons, extra practice, and further capstones are never required. `/review-drill` revisits an earlier concept in a new scenario after a few lessons; it is recall practice, not a gate.

### Mastery rubric

| Dimension | 0 - Missing | 1 - Developing | 2 - Strong |
| :--- | :--- | :--- | :--- |
| Timeline reasoning | Cannot identify waits | Labels states but misorders some events | Correctly accounts for start, yield, resume, and completion |
| Resource bounds | Creates unlimited work | Sets one local limit | Connects limits end to end and defines overload behavior |
| Correctness | Focuses on happy path | Handles errors but misses cancellation/cleanup | Preserves invariants through failure and repeated delivery |
| Ownership | Detached tasks/resources have unclear owners | Most cleanup is explicit | Every task, queue, and resource has a lifecycle owner |
| Measurement | Calls a timing ratio a speedup | Measures one useful metric | Defines workload, timer, validity, assumptions, and tail behavior |
| Transfer | Repeats syntax examples | Maps same pattern to another language | Names semantic differences and runtime responsibilities |

---

## 14. Lab Rules and Environment

### Core requirements

- No external service or daemon
- No network access required
- Deterministic scheduler model where order is the subject
- Loopback sockets only in optional integration exercises
- Disposable files and cleanup assertions
- Python 3.14 using the workspace interpreter, with only the standard library and Rich: the README's **Starter** profile (`scripts/check_environment.py --profile starter`)
- Rich for comparison tables

### Timing discipline

- A deterministic model is used for counts and traces.
- A local timing run is used only when it measures the stated host/runtime boundary.
- Real timing is not embedded as an exact test expectation.
- Work-count ratios are called work-count ratios, not speedups.
- Benchmarks report:
  - workload;
  - concurrency;
  - hardware/runtime;
  - timer boundary;
  - warm-up;
  - sample count;
  - result validity;
  - excluded costs.
- Report the host and timer with any timing; the [observations below](#local-observations-behind-these-rules) show why.

### Safety caps

Labs run on a personal or shared managed machine. No lab may try to exhaust threads, processes, memory, file handles, or sockets.

- An "unbounded" variant is counted in a model, or stopped at a stated hard cap (for example, 200 threads or 10,000 queued items) with an assertion.
- A process lab starts at most a few worker processes.
- A lab finishes in seconds and leaves no running thread, process, timer, or temporary file.

### Host differences that change results

| Behavior | Windows (PowerShell 5.1) | macOS (Apple Silicon) | Lab rule |
| :--- | :--- | :--- | :--- |
| Default `asyncio` event loop | `ProactorEventLoop` (completion-based, IOCP) | Selector loop (readiness-based, `kqueue`) | Teach readiness and completion with the model; label which loop a real run used |
| Event-loop timer wakeups | In steps of about 15.6 ms (observed below) | Not yet measured | Use a virtual clock for timing claims; avoid real sleeps shorter than a few timer steps |
| Process start method | `spawn` | `spawn` | Guard the entry point with `if __name__ == "__main__":` and send only picklable data |
| OS stop signals | `loop.add_signal_handler()` is unavailable | Available | Model a stop request as an in-process event |
| `select.select()` | Sockets only | Sockets, pipes, and files | Use loopback sockets for an optional real readiness demo |

### Local observations behind these rules

Measured on the Windows host on 2026-12-16 with the repository's CPython 3.14.6 (GIL build), and with JDK 25.0.3 for the last row. These are single local observations, not expectations for another machine.

| Observation | Result | Consequence for the track |
| :--- | :--- | :--- |
| Median of 15 sleeps of 50 ms | `time.sleep`: 50.4 ms; `asyncio.sleep`: 62.4 ms | Main lesson 1.2's async row (126.4 ms vs 105.0 ms for the thread pool) matches two waves of these 62 ms wakeups, so the gap reflects timer steps, not task overhead. Timing claims use a virtual clock or name the timer |
| Median of 15 sleeps of 1 ms | `time.sleep`: 1.5 ms; `asyncio.sleep`: 15.3 ms | Do not use short real sleeps to show ordering or overhead |
| `asyncio.timeout(0.05)` around `asyncio.to_thread()` running a 200 ms "charge" | `TimeoutError` at 59 ms with no charge yet; the charge was recorded afterward, and `asyncio.run()` returned at 222 ms | A timeout stops the wait, not the thread, and shutdown waits for the thread: real-Python evidence for `AP 2.3` and `AP 3.6` |
| JDK 25: `orTimeout(50 ms)`, then `cancel(true)`, each on a running 200 ms charge | `TimeoutException` at 63 ms and `CancellationException`, both before any charge; both charges were recorded by 271 ms, and neither task was interrupted | The Java chapter's version of the `AP 2.3` evidence. The 63 ms is consistent with the same Windows timer step |

### Toolchain preflight for language chapters

| Chapter | Check | On the Windows host (2026-12-16) |
| :--- | :--- | :--- |
| `AP 4.2` JavaScript/TypeScript | `node --version` | Not on `PATH` |
| `AP 4.3` Go | `go version` | Not on `PATH` |
| `AP 4.4` Java (chosen) | `java -version` | JDK 25.0.3 LTS (Temurin); chapter facts verified on 2026-12-16 |
| `AP 4.5` C# | `dotnet --version` | Not on `PATH` |
| `AP 4.6` Rust | `cargo --version` | Not on `PATH` |
| `AP 4.7` C++ | `g++ --version`, `clang++ --version`, or `cl` | Not on `PATH` |

Before running Java labs on the Mac, check `java -version` there; installing JDK 25 needs the learner's approval. Without a toolchain, use the reasoning path in [Section 7](#7-language-specific-path).

### Optional external integrations

Any later real-service integration must say:

1. what extra behavior the core model cannot demonstrate;
2. whether it is opt-in;
3. which command starts and stops it;
4. how readiness is checked;
5. how cleanup works;
6. whether the core completion path depends on it.

No real service is needed to start or finish the planned core track.

---

## 15. Proposed File Structure

Only `README.md`, `PLAN.md`, `ROADMAP.md`, and `PROGRESS.md` existed when this plan was written. Everything else is built one lesson at a time, and `PROGRESS.md` records what exists.

```text
Async-Programming/
|-- README.md
|-- PLAN.md
|-- ROADMAP.md
|-- PROGRESS.md
|-- 00-Foundations/
|   |-- 0.1-one-operation-over-time.md
|   |-- 0.2-sequence-concurrency-parallelism.md
|   |-- 0.3-cpu-io-and-mixed-work.md
|   |-- 0.4-continuations-and-state-machines.md
|   |-- 0.5-timelines-critical-paths-and-queues.md
|   `-- labs/
|-- 01-Execution-Techniques/
|   |-- 1.1-callbacks.md
|   |-- 1.2-futures-and-promises.md
|   |-- 1.3-coroutines-and-async-await.md
|   |-- 1.4-threads-and-thread-pools.md
|   |-- 1.5-processes-and-isolation.md
|   |-- 1.6-event-loops-and-non-blocking-io.md
|   |-- 1.7-channels.md
|   |-- 1.8-actors.md  (optional)
|   |-- 1.9-reactive-streams.md  (optional)
|   |-- 1.10-green-and-virtual-threads.md  (optional)
|   `-- labs/
|-- 02-Correctness-And-Composition/
|   |-- 2.1-task-lifetime-and-ownership.md
|   |-- 2.2-fanout-and-fanin.md
|   |-- 2.3-deadlines-timeouts-and-cancellation.md
|   |-- 2.4-errors-partial-failure-and-cleanup.md
|   |-- 2.5-shared-state-and-synchronization.md
|   |-- 2.6-progress-failures.md
|   |-- 2.7-backpressure.md
|   |-- 2.8-retries-and-idempotency.md
|   |-- 2.9-structured-concurrency.md
|   `-- labs/
|-- 03-Performance-And-Operations/
|   |-- 3.1-event-loop-blocking.md
|   |-- 3.2-scheduling-throughput-latency-and-fairness.md
|   |-- 3.3-overload-control.md  (optional)
|   |-- 3.4-observability.md
|   |-- 3.5-deterministic-testing.md
|   |-- 3.6-graceful-shutdown.md
|   |-- 3.7-production-patterns.md  (optional)
|   `-- labs/
|-- 04-Language-Implementations/
|   |-- 4.1-python-asyncio.md
|   |-- 4.2-javascript-and-typescript.md  (optional)
|   |-- 4.3-go.md  (optional)
|   |-- 4.4-java.md  (chosen second language)
|   |-- 4.5-csharp.md  (optional)
|   |-- 4.6-rust.md  (optional)
|   |-- 4.7-cpp-and-runtime-choices.md  (optional)
|   |-- 4.8-cross-language-equivalence.md  (optional)
|   `-- labs/
|-- 05-Capstones/
|   |-- 5.1-timeline-debugger.md
|   |-- 5.2-bounded-event-pipeline.md
|   |-- 5.3-order-aggregator.md
|   |-- 5.4-fulfillment-coordinator.md
|   `-- labs/  (shared capstone helpers live here)
|-- exercises/
|   |-- foundations.md  (10.1: E01-E12)
|   |-- mechanisms.md  (10.2-10.3: E13-E36)
|   |-- correctness.md  (10.4-10.5: E37-E60)
|   |-- performance.md  (10.6-10.7: E61-E84)
|   |-- testing.md  (10.8: E85-E92)
|   |-- architecture.md  (10.9 and drills: E93-E100, A01-A12, M01-M12)
|   |-- bug-hunts.md  (B01-B24)
|   `-- language-transfer.md  (L01-L12)
`-- checklists/
    |-- async-api-contract.md
    |-- benchmark-contract.md
    |-- concurrency-review.md
    |-- shutdown-checklist.md
    `-- production-incident-drills.md
```

### Naming rules

- lesson notes: `<level>.<lesson>-<kebab-case-title>.md`
- Python labs: `snake_case.py`
- Java labs: single-file `PascalCase.java` compact source programs, run with `java -ea`
- exercise IDs remain stable once published
- each exercises file collects the items from its bank sections as their home lessons are built
- bug-hunt IDs remain separate because one lab may generate several mutations
- optional chapters do not block required core progression
- `checklists/` is unnumbered so it does not read as another phase; the root [08-Templates-And-Checklists/](../08-Templates-And-Checklists/) stays the home for cross-track templates and the trade-off matrix

---

## 16. Integration With the Existing Repository

### What stays separate

- root [ROADMAP.md](../ROADMAP.md) and [PROGRESS.md](../PROGRESS.md): this track keeps its own pair, as Design Patterns does
- existing Python dependencies

### Integration (approved 2026-12-16)

1. **Done:** an "Async Programming" row in the root README's Workspace Architecture table, and the Starter profile now names this track.
2. **Rule:** keep root system-design progress separate from async-track progress.
3. **Done:** track routing. The track README says to ask to **continue Async Programming**. [AGENTS.md](../AGENTS.md), `.github/copilot-instructions.md`, and the `learn-topic`, `boss-fight`, and `review-drill` skills and prompts now use a named track's own `ROADMAP.md` and `PROGRESS.md`.
4. **Done:** [ROADMAP.md](ROADMAP.md) and [PROGRESS.md](PROGRESS.md), in the Design Patterns format.
5. **Batch 1:** build AP 0.1 first and link it from the roadmap.
6. **Rule:** teach AP 0.1 before building later lessons, so the learner's feedback can correct the format.
7. **Rule:** build in small, testable batches of one phase or less.
8. **Done:** lesson 1.2 points to this track and explains that its async row's extra time matches the Windows timer steps in [Section 14](#local-observations-behind-these-rules).
9. **Ongoing:** when the learner masters an async trade-off (for example, mutex vs single owner, or block vs reject), add a row to the [technology trade-off matrix](../08-Templates-And-Checklists/technology-tradeoff-matrix.md), as AGENTS.md requires.
10. **Done:** [scripts/check_docs.py](../scripts/check_docs.py) checks relative links, exact filename case, and heading anchors, and `--practice-homes` checks that each practice item in this plan has one home.

The full track should not be added to the main eight-level System Design roadmap as a replacement for 1.2. It is a deep supplemental track.

---

## 17. Build Order After Approval

**Pacing rule:** within every batch, stay at most one lesson ahead of the learner. Build the next lesson while the current challenge is pending, not a whole batch at once.

**Change on 2026-12-29:** the learner asked for every further lesson to be built at once, then paused the build after Milestone A. Milestone A's lessons (`AP 0.3`-`AP 1.7`) and its interview prompts (`M02`, `M03`, `M05`) were built in batch order as untaught drafts. `AP 2.1` onward, `AP 4.4`, Capstone 4, and the optional lessons are not built: build them when the learner asks, or one at a time under the pacing rule when teaching reaches them. Before teaching each prepared lesson, revise it from what teaching the earlier lessons revealed. Other language chapters and Capstones 1-3 still wait for a request.

### Batch 1 - Prove the teaching format

1. Create `ROADMAP.md` and `PROGRESS.md` (done 2026-12-16).
2. Implement AP 0.1, its lab, and its home exercises (`E01`, `E04`).
3. Teach AP 0.1 and collect the challenge response.
4. Adjust the lesson format from that feedback before building AP 0.2.

### Batch 2 - Finish the foundations

1. Implement AP 0.2-AP 0.5 and their home exercises.
2. Keep each lab self-contained; note which clock and trace code repeats, as input for a later capstone helper.
3. Run every foundation lab with the Windows interpreter and record the macOS command. Mark macOS unverified until a native Mac run, as [MAC-AGENT-HANDOFF.md](../MAC-AGENT-HANDOFF.md) does for the main labs.

### Batch 3 - Core mechanisms (Milestone A)

1. Implement AP 1.1-AP 1.3: callbacks, futures, and coroutines.
2. Implement AP 1.4-AP 1.6: threads, processes, and the event loop.
3. Implement AP 1.7: channels.
4. Keep one identical order workload across all technique labs.

### Batch 4 - Correctness (Milestone B)

1. Add AP 2.1-AP 2.4: lifecycle, composition, cancellation, and errors.
2. Add AP 2.5-AP 2.6 with deterministic race and deadlock schedules, including the single-thread race across an `await`.
3. Add AP 2.7-AP 2.9: backpressure, retries, and structured concurrency.

### Batch 5 - Operations and Python (Milestone C)

1. Add AP 3.1, AP 3.2, and AP 3.4-AP 3.6.
2. Add benchmark and trace checklists.
3. Write AP 4.1 by reusing the earlier `asyncio` labs.

### Batch 6 - Java

1. Build `AP 4.4` with the lab conventions in its chapter; the JDK on the Windows host already runs them.
2. Check `java -version` on the Mac before Java labs run there.
3. Add other language chapters only when requested, and transfer drills only where the conceptual outcome changes.

### Batch 7 - Capstones

1. Build the learner's chosen capstone first, with a deliberately broken baseline.
2. Build the others on request.
3. Add review and scoring artifacts for `/boss-fight`.

### Batch 8 - Optional lessons

Build AP 1.8-AP 1.10, AP 3.3, and AP 3.7 on request, in any order after their prerequisites.

---

## 18. Review Checklist for This Plan

Approved on 2026-12-16. The learner made three decisions and asked the mentor to make the rest for good learning.

- [x] The language-neutral-first progression is correct. *Mentor:* it was the original request, and one mental model then carries into both Python and Java.
- [x] The 26-lesson core and the five optional lessons (`AP 1.8`-`AP 1.10`, `AP 3.3`, `AP 3.7`) are the right split. *Learner.*
- [x] Milestones A-C are useful stopping points, in place of the first draft's five lanes. *Mentor:* each ends with a recall drill and is a natural place to pause.
- [x] Keep the first draft's 36-item completion bar. *Learner.* Revision 2 keeps all six counts. It only names the bank sections each count draws from, and requires at least two items from each of 10.2-10.4. The first draft's categories never required an item from 10.3, so the quota could be met without practicing threads, processes, or event loops.
- [x] Python is the executable reference lab language. *Mentor:* the workspace already runs Python 3.14 labs on both hosts, and `asyncio` keeps the event loop visible.
- [x] Second language: Java (`AP 4.4`). *Learner.* The other language chapters are optional.
- [x] Distributed systems, frameworks, brokers, and services stay deferred. *Mentor:* main-track Levels 3-4 teach them; here they would add setup without teaching a new mechanism.
- [x] Keep the structured-concurrency emphasis. *Mentor:* Python's `TaskGroup` and Java's `StructuredTaskScope` are two concrete forms of one rule that prevents leaked tasks and lost errors.
- [x] Capstone 4 is the required capstone, defended with `/boss-fight`. *Mentor:* it is the only capstone that exercises every Milestone B and C outcome. The deterministic version is required; a loopback HTTP version is optional afterward.
- [x] Main lesson 1.2 stays a short bridge. *Mentor.* It now points to this track and explains its Windows timer result.
- [x] Build in the batch order, at most one lesson ahead of the learner. *Mentor:* untaught main-track lessons such as 0.3, 0.5, and 3.4 were each revised twice after they were written and before the learner reached them. *Changed on 2026-12-29 by the learner,* who asked for every further lesson at once; the batch order still holds, and each prepared lesson is revised before it is taught ([Section 17](#17-build-order-after-approval)).

Optional decisions, all the mentor's:

- Formal proofs and model checking are not expanded; enumerating interleavings (`E87`) gives the core benefit. Revisit after Milestone B if wanted.
- No UI event-loop branch: the track targets backend services, and the optional JavaScript chapter covers the browser loop.
- No separate runtime-internals branch: the optional deep dive in `AP 1.6` compares the two real hosts, IOCP on Windows and `kqueue` on macOS.
- Capstone 4 runs as a deterministic model first; its loopback HTTP version is optional.
- Interview prompts `M01`-`M12` run through `/review-drill`, three at a time after each milestone, because short retrieval practice fits one-concept questions better than a 45-minute design interview. One full `/mock-interview` on `A04` follows Milestone C.

---

## 19. Definition of a Good Final Track

The plan is successful only if the finished curriculum lets the learner answer questions like these without guessing:

1. Why can one event-loop thread handle thousands of unfinished network waits but stall on one CPU-heavy loop?
2. Why are a task, a thread, a worker, and a callback not synonyms?
3. Why can four concurrent operations complete in about the slowest operation's time while each operation is no faster?
4. Why does a timeout not prove that an operation had no side effect?
5. Which concurrency limit protects the downstream, the event loop, queue memory, or each?
6. How can a semaphore be used correctly yet still leave unbounded queued tasks?
7. What contract should a parent task impose on children?
8. How do threads, processes, coroutines, actors, and channels change the ownership of state?
9. How can a concurrency race be tested reproducibly?
10. When is it safer to reject work than to queue it?
11. What must be measured before claiming a concurrency technique improved a service?
12. How does the same task graph translate between Python and Java, and which runtime facts would need checking before trusting it in a third language?
13. Why can code on one event-loop thread still sell the last item twice?

That is the intended bar for this track.
