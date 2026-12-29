# Async Programming Roadmap

Follow the core path in order, or name a lesson to jump to it. A lesson with links is prepared; one without links is not built yet. On 2026-12-29 the learner asked for the remaining lessons to be built ahead of teaching, so each prepared lesson is revised from earlier teaching feedback before it is taught. Checkboxes track demonstrated learning, not whether a lesson is prepared. Use [PROGRESS.md](PROGRESS.md) to resume, and the [plan](PLAN.md#6-detailed-lesson-plan) for each lesson's full specification.

```mermaid
flowchart LR
    A[A: Explain the mechanisms] --> B[B: Write correct async code]
    B --> C[C: Operate it]
    C --> D[Java and Capstone 4]
```

## Milestone A: Explain the Mechanisms

- [ ] **AP 0.1 One Operation Over Time**: Identify the start, wait, resume, result, error, and side effect of one operation. [Lesson](00-Foundations/0.1-one-operation-over-time.md) | [Lab](00-Foundations/labs/operation_timeline.py)
- [ ] **AP 0.2 Sequence, Concurrency, and Parallelism**: Explain overlap without confusing it with simultaneous CPU execution. [Lesson](00-Foundations/0.2-sequence-concurrency-parallelism.md) | [Lab](00-Foundations/labs/concurrency_vs_parallelism.py)
- [ ] **AP 0.3 Workload Shapes**: Predict whether overlapping waits, adding CPU workers, or reducing contention will shorten a batch, from what each operation waits for. [Lesson](00-Foundations/0.3-cpu-io-and-mixed-work.md) | [Lab](00-Foundations/labs/workload_shapes.py)
- [ ] **AP 0.4 Continuations and State Machines**: Describe an async operation as explicit state plus a continuation. [Lesson](00-Foundations/0.4-continuations-and-state-machines.md) | [Lab](00-Foundations/labs/manual_coroutine_state_machine.py)
- [ ] **AP 0.5 Timelines, Critical Paths, and Queue Cost**: Estimate which work determines batch completion and which work only increases queued concurrency. [Lesson](00-Foundations/0.5-timelines-critical-paths-and-queues.md) | [Lab](00-Foundations/labs/critical_path_and_queue.py)
- [ ] **AP 1.1 Callbacks**: Explain continuation passing and safely propagate completion once. [Lesson](01-Execution-Techniques/1.1-callbacks.md) | [Lab](01-Execution-Techniques/labs/callback_orders.py)
- [ ] **AP 1.2 Futures and Promises**: Separate a handle to future completion from the work that performs it. [Lesson](01-Execution-Techniques/1.2-futures-and-promises.md) | [Lab](01-Execution-Techniques/labs/future_state_machine.py)
- [ ] **AP 1.3 Coroutines and `async/await`**: Explain what the syntax compiles to and when it can yield. [Lesson](01-Execution-Techniques/1.3-coroutines-and-async-await.md) | [Lab](01-Execution-Techniques/labs/coroutine_scheduler.py)
- [ ] **AP 1.4 Threads and Thread Pools**: Choose a bounded number of OS workers and state what shared state they coordinate. [Lesson](01-Execution-Techniques/1.4-threads-and-thread-pools.md) | [Lab](01-Execution-Techniques/labs/thread_pool_limits.py)
- [ ] **AP 1.5 Processes and Isolation**: Recognize when isolation is worth the cost of starting processes and copying data between them. [Lesson](01-Execution-Techniques/1.5-processes-and-isolation.md) | [Lab](01-Execution-Techniques/labs/process_isolation_model.py)
- [ ] **AP 1.6 Event Loops and Non-Blocking I/O**: Explain how many unfinished I/O waits can be managed by a small readiness scheduler. [Lesson](01-Execution-Techniques/1.6-event-loops-and-non-blocking-io.md) | [Lab](01-Execution-Techniques/labs/tiny_event_loop.py)
- [ ] **AP 1.7 Channels**: Coordinate tasks through bounded communication rather than arbitrary shared state. [Lesson](01-Execution-Techniques/1.7-channels.md) | [Lab](01-Execution-Techniques/labs/channel_pipeline.py)

After this milestone, run `/review-drill Async Programming` on interview prompts [`M02`](exercises/architecture.md#m02---is-more-concurrency-always-more-throughput), [`M03`](exercises/architecture.md#m03---why-did-doubling-workers-not-change-batch-completion-time), and [`M05`](exercises/architecture.md#m05---when-do-you-use-a-thread-instead-of-a-coroutine) from the [plan](PLAN.md#mock-interview-set).

## Milestone B: Write Correct Async Code

- [ ] **AP 2.1 Task Lifetime and Ownership**: Assign an owner to every task and make task completion observable.
- [ ] **AP 2.2 Fan-Out, Fan-In, and Dependency Graphs**: Compose several operations with deliberate completion semantics.
- [ ] **AP 2.3 Deadlines, Timeouts, and Cancellation**: Distinguish giving up waiting from actually stopping the underlying operation.
- [ ] **AP 2.4 Errors, Partial Failure, and Cleanup**: Produce a clear result contract when some async branches fail.
- [ ] **AP 2.5 Shared State, Races, and Synchronization**: Protect an invariant, not merely a variable.
- [ ] **AP 2.6 Deadlock, Livelock, Starvation, and Fairness**: Diagnose lack of progress from evidence rather than guessing "thread problem."
- [ ] **AP 2.7 Bounded Buffers and Backpressure**: Keep unfinished work bounded and make overload behavior explicit.
- [ ] **AP 2.8 Retries, Idempotency, and Repeated Effects**: Avoid turning uncertain completion into duplicate side effects.
- [ ] **AP 2.9 Structured Concurrency**: Make task subgraphs obey a clear scope, cancellation, and completion rule.

After this milestone, run `/review-drill Async Programming` on prompts `M04`, `M06`, `M08`, `M10`, and `M11`.

## Milestone C: Operate It

- [ ] **AP 3.1 Event-Loop Blocking and Offloading**: Detect and remove work that prevents ready tasks from running.
- [ ] **AP 3.2 Scheduling, Throughput, Latency, and Fairness**: Optimize the right objective without hiding tail latency or starvation.
- [ ] **AP 3.4 Async Observability**: Reconstruct an operation's timeline across tasks, workers, and waits.
- [ ] **AP 3.5 Deterministic Testing and Fault Injection**: Reproduce a concurrency bug by controlling the schedule rather than hoping to trigger a race.
- [ ] **AP 3.6 Shutdown, Resource Lifetime, and Leak Prevention**: Stop an async program without abandoning accepted work, leaks, or frozen shutdown.
- [ ] **AP 4.1 Python and `asyncio`**: Map each mechanism onto Python's coroutines, tasks, and event loop.

After this milestone, run `/review-drill Async Programming` on prompts `M01`, `M07`, `M09`, and `M12`, then one full `/mock-interview` on architecture drill `A04`.

## Track Completion

- [ ] **AP 4.4 Java**: Translate the same mechanisms to executors, futures, virtual threads, and structured scopes.
- [ ] **36 practice items** across the categories in [Section 13 of the plan](PLAN.md#13-assessment-and-completion-rules).
- [ ] **Capstone 4, Resilient Order Fulfillment Coordinator**: Build the deterministic version and defend it with `/boss-fight`.

## Optional

Come back by name after the listed prerequisite. None of these blocks a milestone.

- [ ] **AP 1.8 Actors**: Decide when serializing state changes behind a mailbox makes invariants easier. After `AP 1.7`; best after `AP 2.5`.
- [ ] **AP 1.9 Reactive Streams**: Represent asynchronous sequences whose consumer controls demand. After `AP 1.7`; best after `AP 2.3` and `AP 2.7`.
- [ ] **AP 1.10 Green and Virtual Threads**: Separate logical thread syntax from the physical scheduling resource. After `AP 1.4` and `AP 1.6`; pairs well with the Java chapter.
- [ ] **AP 3.3 Overload Control**: Refuse or reduce work before a system becomes unable to finish useful work. After `AP 2.7` and `AP 3.2`.
- [ ] **AP 3.7 Production Pattern Catalog**: Recognize a recurring async problem and combine no more mechanisms than the contract needs. After Milestone B; best after `AP 3.6`.
- Other language chapters: JavaScript/TypeScript (`AP 4.2`), Go (`AP 4.3`), C# (`AP 4.5`), Rust (`AP 4.6`), C++ (`AP 4.7`), and the cross-language comparison (`AP 4.8`). Capstones 1-3 are also optional.
