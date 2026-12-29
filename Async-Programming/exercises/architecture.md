# Architecture and Interview Practice

Items from [Section 10.9 of the plan](../PLAN.md#109-architecture-interview-and-capstone-problems) (`E93`-`E100`), its [architecture drills](../PLAN.md#architecture-and-interview-drill-set) (`A01`-`A12`), and its [mock-interview prompts](../PLAN.md#mock-interview-set) (`M01`-`M12`). Every architecture drill is answered under the plan's five headings: (1) the work and dependency graph; (2) what is concurrent and what is parallel; (3) the bounds and overload policy; (4) the failure, timeout, retry, and cancellation contract; (5) what evidence would disprove the proposed design. Mock-interview prompts are recall practice for `/review-drill`, three at a time after the milestone that lists them. Each home lesson adds its items here when it is built. Every item gives the problem, the required output, and what a correct answer must contain. Answers are reviewed in a teaching chat, not stored here.

<!-- E93: AP 2.9 builder replaces this line -->

<!-- E94: Capstone 4 builder replaces this line -->

<!-- E95: AP 2.7 builder replaces this line -->

<!-- E96: AP 1.8 builder replaces this line -->

<!-- E98: AP 1.9 builder replaces this line -->

<!-- E99: AP 3.3 builder replaces this line -->

<!-- E100: Capstone 4 builder replaces this line -->

<!-- A01: AP 2.2 builder replaces this line -->

<!-- A02: AP 2.7 builder replaces this line -->

<!-- A03: AP 2.3 builder replaces this line -->

<!-- A04: AP 2.7 builder replaces this line -->

<!-- A05: AP 2.4 builder replaces this line -->

<!-- A06: AP 2.8 builder replaces this line -->

<!-- A07: AP 3.3 builder replaces this line -->

<!-- A08: AP 3.7 builder replaces this line -->

<!-- A09: AP 4.1 builder replaces this line -->

<!-- A10: AP 2.8 builder replaces this line -->

<!-- A11: AP 3.6 builder replaces this line -->

<!-- A12: AP 2.5 builder replaces this line -->

<!-- M01: Coordinator builder replaces this line -->

## M02 - Is more concurrency always more throughput?

- **Milestone:** A. **Home lessons:** [AP 0.3, Workload Shapes](../00-Foundations/0.3-cpu-io-and-mixed-work.md) and [AP 0.5, Timelines, Critical Paths, and Queue Cost](../00-Foundations/0.5-timelines-critical-paths-and-queues.md); [AP 2.7](../PLAN.md#ap-27---bounded-buffers-and-backpressure) and [AP 3.2](../PLAN.md#ap-32---scheduling-throughput-latency-and-fairness) return to it with real queues and measurements.
- **Prompt:** An interviewer says: "Our order-enrichment service allows 50 enrichments in progress at once. If we allow 500, will it finish more orders per second?" Answer out loud or in writing in about two minutes, before you look at the list below.
- **Required output:** A conditional answer: what sets throughput, one formula with every variable named, one case where more concurrency raises throughput, one where it does not, and the measurement that would tell you which case you are in.
- **A correct answer contains:**
  - throughput as completions per unit time, and concurrency as the number of operations in progress, kept distinct;
  - the bottleneck: the resource whose total work divided by its capacity is largest (cores, a lock, a store's slots, a fixed set of connections), which caps completions however many operations are in progress;
  - more concurrency helps only while the bottleneck sits idle because operations are waiting, for example overlapping waits on a wait-dominated card;
  - once a shared resource is the bottleneck, extra operations in progress only lengthen its line, as in AP 0.3's start-limit run;
  - Little's Law, $L = \lambda W$, with each variable named: at a fixed completion rate, more operations inside means longer time inside, which is queue time, not extra completions, as in AP 0.5's overloaded queue;
  - at least one way real systems lose throughput as concurrency grows: handoff and switching costs, a lock convoy, or running out of memory or connections;
  - the evidence that settles it: completions per second, the bottleneck's busy fraction, and queue length or latency percentiles as the limit grows, and where throughput stops rising.

## M03 - Why did doubling workers not change batch completion time?

- **Milestone:** A. **Home lessons:** [AP 0.2, Sequence, Concurrency, and Parallelism](../00-Foundations/0.2-sequence-concurrency-parallelism.md), [AP 0.3, Workload Shapes](../00-Foundations/0.3-cpu-io-and-mixed-work.md), and [AP 0.5, Timelines, Critical Paths, and Queue Cost](../00-Foundations/0.5-timelines-critical-paths-and-queues.md).
- **Prompt:** An interviewer says: "The nightly order-export batch took 40 minutes with 8 workers. We doubled the pool to 16 workers and it still takes 40 minutes. What could explain that, and how would you find out which explanation is true?"
- **Required output:** At least three distinct explanations, each tied to the lower-limit term it represents, and for each one the measurement or trace that would confirm or rule it out, plus the change that would actually shorten the batch.
- **A correct answer contains:**
  - the floors, with their variables named: $T_{batch} \ge \max(W_{cpu}/N,\ \max_r W_r/C_r,\ \max_i T_i)$ from AP 0.3 and $T \ge \max(T_{critical}, W/N)$ from AP 0.5, and the point that doubling $N$ halves only the work-per-worker term;
  - a critical path or one long operation as the floor: more workers cannot shorten a chain of dependent steps;
  - a shared resource as the bottleneck (a lock, a store with few slots, a connection pool, one downstream service): more workers only lengthen its line;
  - workers that cannot compute at the same instant: fewer cores than workers, or Python threads doing pure-Python CPU work in the standard build;
  - waits that were already overlapped, so the extra workers mostly sat idle;
  - the check that tells these apart: a timeline or trace of the batch showing where each operation spends its time (running, waiting, or in line, and for which resource), compared with each floor term computed from the numbers;
  - a fix matched to the cause: shorten or split the critical path, cut the hold time or add slots, overlap the waits, or move CPU work to processes.

<!-- M04: Coordinator builder replaces this line -->

## M05 - When do you use a thread instead of a coroutine?

- **Milestone:** A. **Home lessons:** [AP 1.3, Coroutines and `async/await`](../01-Execution-Techniques/1.3-coroutines-and-async-await.md), [AP 1.4, OS Threads and Thread Pools](../01-Execution-Techniques/1.4-threads-and-thread-pools.md), and [AP 1.6, Non-Blocking I/O and Event Loops](../01-Execution-Techniques/1.6-event-loops-and-non-blocking-io.md), with [AP 0.3, Workload Shapes](../00-Foundations/0.3-cpu-io-and-mixed-work.md) for the shape of the work and [AP 1.5, Processes and Isolation](../01-Execution-Techniques/1.5-processes-and-isolation.md) for the CPU-bound case; [AP 3.1](../PLAN.md#ap-31---event-loop-blocking-and-offloading) and [AP 4.1](../PLAN.md#ap-41---python-coroutines-and-asyncio) return to it with real `asyncio` offloading.
- **Prompt:** An interviewer says: "Our order service is written with `asyncio`. One new step calls a vendor's label library that only has a blocking API; another computes a packing plan in pure Python. Which of them would you run in a thread instead of as a coroutine, and when is neither the right answer?" Answer out loud or in writing in about two minutes, before you look at the list below.
- **Required output:** A decision rule that covers at least three cases (a blocking call with no non-blocking version, CPU-bound Python work, many concurrent waits on non-blocking I/O), what each choice costs, how the threads are bounded and connected back to the async code, and the measurement that would show the choice was wrong.
- **A correct answer contains:**
  - who decides when work switches: a coroutine gives up the loop's thread only at an `await` that really yields (cooperative scheduling), so a blocking call or a long computation inside `async def` stalls every other task on the loop, as in AP 1.3 and AP 1.6; the OS preempts a thread whenever it chooses, and a blocking call holds only its own thread, as in AP 1.4;
  - use a thread for a call that blocks and has no non-blocking or async version (a blocking SDK or driver, ordinary file I/O, a library that sleeps), so the loop keeps turning; in Python, `asyncio.to_thread(fn, *args)` or `loop.run_in_executor(pool, fn, *args)` runs it on a pool thread and gives the coroutine something to `await`;
  - prefer coroutines for many concurrent waits on non-blocking I/O: a waiting task is a suspended frame that the loop resumes when its reply is ready, while every thread has its own stack and is scheduled by the kernel, so thousands of mostly idle threads cost more memory and switching than thousands of tasks;
  - CPU-bound pure-Python work: in the standard build, neither a coroutine nor extra threads adds a core, because the GIL lets one thread compute at a time while waits still overlap (AP 1.4's 4 packing plans took 20 ms on 4 threads, as on one); a thread does not stop such work from slowing the loop, because the two take turns with the GIL; use processes (AP 1.5) or the free-threaded build, and pay their start-up and copy costs;
  - bound the threads: size the pool from the downstream limit, as in AP 1.4's $N_{useful} = \lceil (C_s / T_s) \cdot T_{hold} \rceil$, rather than one thread per request; past that size, extra threads only stand in the downstream's line;
  - shared state: a thread can be preempted between any two instructions, so state it shares with the loop or with other threads needs a lock or a hand-over through a queue or a future, while a coroutine can be interrupted only at its `await`s;
  - cancellation and shutdown: running thread work cannot be cancelled from outside; a timeout around `asyncio.to_thread()` stops the caller's wait, not the work ([observed on this host](../PLAN.md#local-observations-behind-these-rules)), and `asyncio.run()` waits for the default executor's threads before it returns;
  - the evidence that decides: event-loop lag (how late ready callbacks start, as in AP 1.6) and per-request latency before and after offloading; the pool's queue length and the downstream's busy fraction for threads; cores busy and throughput as workers grow for CPU work.

<!-- M06: Coordinator builder replaces this line -->

<!-- M07: Coordinator builder replaces this line -->

<!-- M08: Coordinator builder replaces this line -->

<!-- M09: Coordinator builder replaces this line -->

<!-- M10: Coordinator builder replaces this line -->

<!-- M11: Coordinator builder replaces this line -->

<!-- M12: Coordinator builder replaces this line -->
