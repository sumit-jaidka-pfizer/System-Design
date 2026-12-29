# Mechanisms Exercises

Items from Sections [10.2](../PLAN.md#102-callbacks-futures-and-coroutines) and [10.3](../PLAN.md#103-threads-processes-and-event-loops) of the plan (`E13`-`E36`). Each home lesson adds its items here when it is built. Every item gives the problem, the required output, and what a correct answer must contain. Answers are reviewed in a teaching chat, not stored here. Coding items ask for a script of your own under `Async-Programming/practice/` whose `assert` checks make it exit 0 only when it is correct.

## E13 - Callback-based order lookup with success and error callbacks

- **Level:** B. **Home lesson:** [AP 1.1, Callbacks and Inversion of Control](../01-Execution-Techniques/1.1-callbacks.md)
- **Problem:** Implement a callback-based order lookup with success and error callbacks.
- **Setup:** Write a new script of your own at `Async-Programming/practice/e13_callback_lookup.py` (create the folder if it is not there), using only the standard library (Rich is optional). Nothing sleeps for real: use a virtual clock in whole milliseconds and a small event loop that runs timer events earliest-due first (your [E12](foundations.md#e12---a-tiny-virtual-clock-with-timer-events) clock is fine). The store holds one order, `{42: "2 items, packed"}`. Write `get(order_id, on_success, on_error)`: it registers both callbacks, returns at once, and when the reply is due 3 ms later invokes exactly one of them: `on_success(record)` if the order exists, otherwise `on_error("order <id> not found")`. A callback must never run inside `get`.
- **Required output:** Correct success and failure paths.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes;
  - a check that order 42 invokes the success callback exactly once, with the record, at 3 ms, and never the error callback;
  - a check that order 99 invokes the error callback exactly once, with the error text, and never the success callback;
  - a check that neither callback has run when `get` returns (for example, a line the caller appends right after `get` comes before the callback's line in a shared log);
  - a check that two lookups registered back to back (42 then 99) each complete once, independently of each other;
  - one or two sentences on what the caller trusts `get` to do once it has handed over its callbacks.

## E14 - Enforce a once-only completion contract

- **Level:** I. **Home lesson:** [AP 1.1, Callbacks and Inversion of Control](../01-Execution-Techniques/1.1-callbacks.md)
- **Problem:** Enforce a once-only completion contract for a faulty callback source.
- **Setup:** Write a new script of your own at `Async-Programming/practice/e14_once_only.py`, using only the standard library and a virtual clock (no real sleeps). Build a faulty source `get(order_id, on_success, on_error)` for order 42 (record `"2 items, packed"`) that can be switched between five behaviors: (1) correct: success once at 3 ms; (2) calls success twice, at 3 and 5 ms; (3) calls success at 3 ms, then error `"lookup timed out"` at 5 ms; (4) calls error at 3 ms, then success at 5 ms; (5) never calls back. The caller's success callback writes one receipt line to a list; its error callback writes one error line. Write a guard that wraps both callbacks so that the caller sees at most one completion, and that records every call it refuses. Your guard may not change the source.
- **Required output:** Duplicate completion ignored or detected.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes;
  - for each of the five behaviors, the receipt and error-line counts with and without the guard, asserted (a small table printed is a plus);
  - a check that the guard records the refused calls, with which kind (success or error) came second;
  - a check that the guard marks the operation complete *before* it calls through, shown by a callback that triggers a second completion from inside the first one;
  - a detection of behavior (5): when the loop has nothing left to run, the lookup is reported as stuck rather than silently missing;
  - two or three sentences on why the guard cannot fix behavior (5), and what would (see [AP 2.3](../PLAN.md#ap-23---deadlines-timeouts-and-cancellation)).

## E15 - Refactor nested callbacks into named continuations

- **Level:** I. **Home lesson:** [AP 1.1, Callbacks and Inversion of Control](../01-Execution-Techniques/1.1-callbacks.md)
- **Problem:** Refactor nested callbacks into named continuations without changing behavior.
- **Setup:** Write a new script of your own at `Async-Programming/practice/e15_named_continuations.py`, using only the standard library. Copy the `Loop` and `Services` classes and the constants from [the AP 1.1 lab](../01-Execution-Techniques/labs/callback_orders.py) (or write your own with the same costs: A, B, C each send 1 ms and check 1 ms, waits 3, 2, and 4 ms, build D 1 ms; one worker; replies invoked later from the loop). Start from this nested summary, which requests stock before the quote:

  ```python
  def summary(svc, order_id, on_done, on_fail):
      def on_record(record):
          svc.loop.run_step("A", 1)
          parts, failed = {}, False

          def on_stock(stock):
              svc.loop.run_step("B", 1)
              if failed:
                  return
              parts["stock"] = stock
              if len(parts) == 2:
                  svc.loop.run_step("D", 1)
                  on_done(f"{record}; {parts['stock']}; {parts['quote']}")

          def on_quote(quote):
              svc.loop.run_step("C", 1)
              if failed:
                  return
              parts["quote"] = quote
              if len(parts) == 2:
                  svc.loop.run_step("D", 1)
                  on_done(f"{record}; {parts['stock']}; {parts['quote']}")

          def on_part_error(step, error):
              nonlocal failed
              svc.loop.run_step(step, 1)
              if not failed:
                  failed = True
                  on_fail(error)

          svc.check(order_id, on_stock, lambda e: on_part_error("B", e))
          svc.quote(order_id, on_quote, lambda e: on_part_error("C", e))

      svc.get(order_id, on_record, lambda e: (svc.loop.run_step("A", 1), on_fail(e)))
  ```

  Rewrite it as named continuations: top-level functions only (no function defined inside another, no `lambda`), sharing one small state record, with the join written once.
- **Required output:** Same result and clearer control flow.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes;
  - runs of both versions for orders 42 (success), 43 (out of stock), and 99 (not found), with the trace marks, the outcome, its time, and the callback counts asserted identical between the two versions;
  - the expected completion time for order 42 asserted from the costs (stock is requested first here, so work it out rather than copying the lab's figure);
  - a check, using `ast`, that the refactored version defines no function inside another function;
  - a short before/after comparison: nesting depth, number of places that handle errors, and number of copies of the "both parts are here" join;
  - one or two sentences on what the refactor did *not* fix (for example, the join and the failed checks still written by hand, and no cancellation of the other request).

## E16 - Minimal Future with four states

- **Level:** B. **Home lesson:** [AP 1.2, Futures, Promises, and Completion Handles](../01-Execution-Techniques/1.2-futures-and-promises.md)
- **Problem:** Implement a minimal Future with pending, fulfilled, rejected, and cancelled states.
- **Setup:** Write a new script of your own at `Async-Programming/practice/e16_minimal_future.py` using only the standard library (Rich optional). Give it a tiny event queue (a list of callables run in order is enough; no real time is needed) and two classes: a `Future` with the consumer API `done()`, `cancelled()`, `result()`, `exception()`, `add_done_callback(fn)`, `cancel()`, and a `Resolver` that owns one future and is the only public way to `fulfill(value)` or `reject(error)` it. Every callback must be queued, never called inside the settling call. Record each future's transitions in a list. Use orders as data: fulfill with "2 items, packed", reject with an error saying "order 99 not found". The script must `assert` each check below and exit 0 only when all pass.
- **Required output:** State-transition tests.
- **A correct answer contains:**
  - Tests for each legal transition: PENDING to FULFILLED, PENDING to REJECTED, and PENDING to CANCELLED, each checking the recorded transition list and what `result()` and `exception()` then return or raise.
  - Tests for each illegal transition: settling a settled future a second time (fulfill after fulfill, reject after fulfill, fulfill after cancel) raises an invalid-state error and leaves the first outcome unchanged; `cancel()` on a settled future returns `False` and changes nothing.
  - Tests that `result()` and `exception()` on a pending future raise an invalid-state error.
  - Subscription tests: a callback added before settling and one added after settling each run exactly once, neither runs during the settle call itself, and callbacks on one future run in the order they were added.
  - A test that cancelling a pending future runs its callbacks.
  - A test that a future whose resolver is never used is still pending after the event queue is empty, and that the consumer-side object offers no way to settle it.

## E17 - Chaining and error mapping for the minimal Future

- **Level:** I. **Home lesson:** [AP 1.2, Futures, Promises, and Completion Handles](../01-Execution-Techniques/1.2-futures-and-promises.md)
- **Problem:** Add chaining and error mapping to the minimal Future.
- **Setup:** Write a new script of your own at `Async-Programming/practice/e17_future_chain.py` (copy your E16 classes into it, standard library only, Rich optional). Add `then(on_fulfilled=None, on_rejected=None)` returning a derived future, with the AP 1.2 rules: a fulfilled source runs `on_fulfilled` (or copies the value if there is none); a rejected source runs `on_rejected` (or copies the same error object if there is none); a handler's return value fulfills the derived future and a raised error rejects it; a cancelled source cancels the derived future without running a handler; a derived future that is already settled ignores its source. Count an error as observed when it is read with `result()` or `exception()` or handed to a still-pending derived future, and count unobserved rejected futures when the queue is empty. Build the chain `lookup -> then(format) -> then(None, to_not_found) -> then(show, show_error)` for order 42 ("2 items, packed") and order 99 (rejected with `LookupFailed`), where `to_not_found` raises a `NotFound` domain error from the `LookupFailed`. The script must `assert` each case below and exit 0 only when all pass.
- **Required output:** Correct propagation tests.
- **A correct answer contains:**
  - A test that order 42's value is transformed through each link, with every derived future fulfilled and the error handlers never called.
  - A test that order 99's rejection skips `format`, reaches the first link with an error handler, and that the copied error is the same object as the lookup's error.
  - A test that error mapping produces `NotFound` with the original `LookupFailed` as its `__cause__`, and that a later error handler's return value turns the chain back into a fulfilled future (recovery).
  - A test that a fulfillment handler which raises rejects its derived future, and that the next fulfillment handler is skipped.
  - Cancellation tests: cancelling a source cancels every future derived from it without running their handlers, and cancelling a derived future leaves its source to settle normally.
  - Unobserved-failure tests: a chain ending in a link with no error handler leaves exactly one unobserved rejected future (name which), and a chain ending in an error handler leaves none.

<!-- E18: AP 2.2 builder replaces this line -->

<!-- E19: AP 2.2 builder replaces this line -->

<!-- E20: AP 2.2 builder replaces this line -->

<!-- E21: AP 2.8 builder replaces this line -->

## E22 - Translate a three-await summary into callbacks and resume state

- **Level:** B. **Home lesson:** [AP 1.3, Coroutines and `async/await`](../01-Execution-Techniques/1.3-coroutines-and-async-await.md)
- **Problem:** Translate an `await` function into callback registration and resume state.
- **Setup:** Write a new script of your own at `Async-Programming/practice/e22_await_to_callbacks.py`, using only the standard library (Rich optional) and a virtual clock in milliseconds. Build a small scheduler like the lab's: one worker, events ordered by due time, ties in the order they were added; a step that runs moves the clock forward by its cost. Translate this coroutine:

  ```python
  async def stock_summary(order_id, desk):
      record = await desk.fetch(order_id, "orders store")   # send 1 ms, wait 3 ms
      check_record(desk, order_id, record)                  # 1 ms; a missing record raises "order <id> not found"
      stock = await desk.fetch(order_id, "stock service")   # send 1 ms, wait 2 ms
      check(desk, order_id, stock)                          # 1 ms
      return build(desk, order_id, record, stock)           # 1 ms: "<record>, <stock>"
  ```

  The orders store has `42: "2 items"` and `43: "3 items"` (99 is missing); the stock service says `"in stock"` for 42 and 43. Orders 42, 99, 43 arrive at 0, 1, 2 ms. Run the coroutine form with a minimal task (a `send` loop that waits on the future the coroutine yields), and the translation: no `async def`, no `await`, no generator. The translation is one object per order with an explicit resume point (for example `"START"`, `"AFTER_LOOKUP"`, `"AFTER_STOCK"`) plus fields for the saved values, and a single `resume(reply)` function that it registers as the callback for each request. Record every step as a log line, and draw each order's trace with the lab's marks (`1` running, `.` waiting, `-` reply here but the worker busy).
- **Required output:** Equivalent trace.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes;
  - a check that both forms produce identical log lines, identical per-order traces, and the same completion order and finish times;
  - a check that creating each form runs nothing until the scheduler runs (the log is empty after creation);
  - a check that order 99 ends with its error in both forms and never sends the stock request;
  - for order 42, the translation's resume point and saved fields recorded at each suspension, matching the coroutine's `inspect.getcoroutinelocals` at the same moment;
  - one or two sentences naming what in your translation plays the part of the coroutine's frame, its resume point, and the task's `send`.

<!-- E23: AP 1.9 builder replaces this line -->

## E24 - Implement a trampoline for a very long continuation chain

- **Level:** A. **Home lesson:** [AP 1.1, Callbacks and Inversion of Control](../01-Execution-Techniques/1.1-callbacks.md)
- **Problem:** Implement a trampoline for continuation chains that exceed call-stack depth.
- **Setup:** Write a new script of your own at `Async-Programming/practice/e24_trampoline.py`, using only the standard library, with no event loop and no threads. The fixed input is a chain of **100,000** continuations: step `i` adds `i` to a running total and then continues with step `i + 1`; after step 100,000 the chain finishes with the total. First write it in plain continuation-passing style (each step calls the next continuation directly) and show that it fails. Then write a trampoline: each step *returns* a small object meaning "call this next" or "done, here is the value", and one driver loop keeps calling until it gets a value. Do not raise the recursion limit (leave it at CPython's default of 1000, and set it explicitly so the result does not depend on the caller).
- **Required output:** No recursion overflow at a fixed input.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes;
  - a check that the direct version raises `RecursionError` for the fixed input (caught safely), and how many steps it finished first;
  - a check that the trampolined version returns the correct total for the fixed input, computed by a formula rather than typed in;
  - a check that the deepest call-stack depth seen inside a step is the same for chains of 10 and 100,000 steps;
  - a step that raises an exception part-way through (for example at step 50,000), with a check that the exception reaches the code that started the trampoline;
  - two or three sentences comparing your trampoline with an event loop running deferred callbacks, and what each costs per step.

## E25 - Build a bounded thread-pool work queue

- **Level:** B. **Home lesson:** [AP 1.4, OS Threads and Thread Pools](../01-Execution-Techniques/1.4-threads-and-thread-pools.md)
- **Problem:** Build a bounded thread-pool work queue.
- **Setup:** Write a new script of your own at `Async-Programming/practice/e25_bounded_pool.py`, using only `threading`, `queue`, and other standard-library modules (no `concurrent.futures`; Rich optional). Your pool has a fixed size of **N = 3** OS threads, started once and reused, and a work queue that holds at most **K = 4** waiting jobs: `queue.Queue(maxsize=4)`, whose `put` waits while the queue is full (a bounded queue; [AP 2.7](../PLAN.md#ap-27---bounded-buffers-and-backpressure) covers what else a full queue can do). The main thread submits **20** jobs with IDs 0-19 in order. Each job marks itself active, blocks in `time.sleep(0.05)` (a stand-in for a store wait), records its ID, and marks itself inactive. Keep every shared counter and list behind one `threading.Lock`. Record the queue's length each time a job is put in. When all 20 are submitted, tell the threads to stop (a stop marker per thread, or `queue.Queue.shutdown()`, present in Python 3.13 and later) and join them. Assert counts and states only, never elapsed times.
- **Required output:** Active-thread and queue bounds.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes;
  - a check that no more than N jobs were ever active at once, and a check that N were active at some moment that does not depend on timing (for example, the first N jobs wait at a `threading.Barrier(N)` before sleeping);
  - a check that the work queue never held more than K jobs;
  - a check that every submitted job ran exactly once (the recorded IDs, sorted, are 0-19 with no repeats) and that at most N distinct thread names ran them;
  - a check that `threading.active_count()` after the joins equals its value before the pool started;
  - one run with the queue bound removed (`maxsize=0`), printing the largest queue length it reached, and two sentences on what the bound changes for the main thread that submits.

## E26 - Add graceful close and drain to the thread pool

- **Level:** I. **Home lesson:** [AP 1.4, OS Threads and Thread Pools](../01-Execution-Techniques/1.4-threads-and-thread-pools.md)
- **Problem:** Add graceful close and drain semantics to the thread pool.
- **Setup:** Extend your pool from [E25](#e25---build-a-bounded-thread-pool-work-queue) (same file or `Async-Programming/practice/e26_pool_close.py`; standard library only, no `concurrent.futures`). Give it `submit(job)` and `close(cancel_pending: bool)`. An *accepted* job is one whose `submit` returned without an error. After `close` begins, every new `submit` must raise an exception of your own (for example `PoolClosed`). With `cancel_pending=False`, `close` drains: every accepted job runs, then the threads are joined. With `cancel_pending=True`, jobs already running finish, every accepted job not yet started is reported as cancelled and never starts, then the threads are joined. Either way `close` returns only after every thread has ended. Use a pool of **N = 2** threads and **6** jobs (IDs 0-5). Make the timing deterministic: jobs 0 and 1 block on a `release` `threading.Event`. The test waits until both have started, then calls `close` from a helper thread. Inside `close`, after marking the pool closed and (when cancelling) taking jobs 2-5 out of the queue, set a second Event, `closing`. The test waits on `closing` before it sets `release`, so jobs 2-5 are still queued when `close` begins on every run, however busy the host is. Compare your rules with `ThreadPoolExecutor.shutdown(wait=True, cancel_futures=...)` from the home lesson.
- **Required output:** No accepted task lost or started after close.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes;
  - a check that a `submit` after `close` begins raises your exception and that the refused job never runs;
  - for the drain run, a check that all 6 accepted jobs ran exactly once;
  - for the cancel run, a check that jobs 0 and 1 finished, jobs 2-5 are reported cancelled, and the ran-set plus the cancelled-set equals the accepted set (nothing lost, nothing counted twice);
  - a check that no job started after `close` returned (record a start order or a flag set when `close` returns), and that `threading.active_count()` is back to its starting value;
  - two sentences on where a job could slip through if the "closed" flag were checked without the lock that guards the queue, and which line of your code prevents it.

## E27 - Run a CPU-heavy packing plan in a process pool

- **Level:** I. **Home lesson:** [AP 1.5, Processes and Isolation](../01-Execution-Techniques/1.5-processes-and-isolation.md)
- **Problem:** Run a CPU-heavy task in a process pool and serialize only the required data.
- **Setup:** Write a new script of your own at `Async-Programming/practice/e27_process_pool.py` (create the folder if it is not there), using only the standard library (Rich is optional). In the caller, build an order book: a dict of 20 order records (IDs 1 to 20), each with an `id`, a `customer` dict, an `items` list (1 to 6 items, each with a `sku` and a `qty`), and a `history` list of 50 status strings. The packing job needs only the order ID and the total quantity. Its CPU-heavy part: compute the boxes needed, `ceil(total_qty / 2)`, and then a deliberate checksum loop of 2,000,000 integer additions whose result the job also returns. The job also adds 1 to a module global `JOBS_DONE` (0 when the module loads) and returns its new value, together with its process ID (`os.getpid()`). Run all 20 jobs on a `ProcessPoolExecutor(max_workers=2)` (never more than 2 worker processes), then write each returned plan into the caller's records yourself. Payload limit: the pickled arguments of every single job (`pickle.dumps` of the argument tuple, default protocol) must be at most 64 bytes.
- **Required output:** Isolation and output checks.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes, with all pool code under an `if __name__ == "__main__":` guard and the job as a top-level function;
  - a check that every job's boxes and checksum equal values the caller computes independently;
  - a check that the job ran in a different process from the caller (its returned PID), and that at most 2 distinct worker PIDs were seen;
  - the isolation check on `JOBS_DONE`: after all 20 jobs, the caller's own `JOBS_DONE` is still 0, while for each worker PID the counts it returned are exactly 1, 2, 3, and so on up to the number of jobs that PID ran, and those numbers of jobs add up to 20;
  - the payload check: the largest pickled argument tuple is at most 64 bytes, and, for contrast, the size printed for one whole order record;
  - a check that the pool was shut down (leave its `with` block, then show that a new `submit` raises `RuntimeError`);
  - one sentence on what would change if the job needed a 10,000-SKU catalog, and where you would load it.

## E28 - A tiny event loop with ready and timer queues

- **Level:** I. **Home lesson:** [AP 1.6, Non-Blocking I/O and Event Loops](../01-Execution-Techniques/1.6-event-loops-and-non-blocking-io.md)
- **Problem:** Implement a tiny event loop with a ready queue and a timer queue, whose event order is fully determined by its turn rules.
- **Setup:** Write a new script of your own at `Async-Programming/practice/e28_event_loop.py` (create the folder if it is not there), using only the standard library (Rich is optional). You may start from your [E12](foundations.md#e12---a-tiny-virtual-clock-with-timer-events) clock. Times are whole virtual milliseconds; nothing sleeps for real. Build a `Loop` class with:
  - `now`: the virtual clock, starting at 0. A callback may call `loop.spend(ms)` to say it used `ms` of CPU, which moves the clock forward.
  - `call_soon(fn)`, `call_at(when, fn)`, and `call_later(delay, fn)`, each returning a handle with `cancel()`. `call_at` raises `ValueError` for a time earlier than `now`.
  - `run_once()`: one turn using the lesson's rules 1, 2, 4, and 5 (no I/O yet): drop cancelled timers at the front; if nothing is ready, advance the clock to the next timer; move due timers to the ready queue, earliest first, ties in the order scheduled; run exactly the callbacks that were in the ready queue at that point, skipping cancelled ones. Return `False` when nothing is left.
  - `run()`: call `run_once()` until it returns `False`, raising `RuntimeError` after 1,000 turns. Record each turn as (turn, clock, labels run).
- **Required output:** Deterministic event order.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes;
  - a check that `call_soon` callbacks run in the order they were scheduled;
  - a check that timers run by due time, and that two timers due at the same time run in the order they were scheduled, even when scheduled in reverse due-time order with other timers in between;
  - a check that a callback scheduled with `call_soon` during a turn runs in the next turn, not the current one: after the timers that were already due in this turn, and before a timer that falls due later; and that a callback which keeps rescheduling itself makes `run()` raise `RuntimeError`;
  - checks that a cancelled `call_soon` handle and a cancelled timer never run, and that a timer cancelled by an earlier callback in the same turn is not run either;
  - a check, after every turn, that the clock never went backward and that no timer ran before its due time;
  - the recorded per-turn trace for one mixed example of your own (at least two turns with the same clock), with one sentence per turn saying which rule produced it.

## E29 - Resume a callback only when its source is ready

- **Level:** A. **Home lesson:** [AP 1.6, Non-Blocking I/O and Event Loops](../01-Execution-Techniques/1.6-event-loops-and-non-blocking-io.md)
- **Problem:** Add simulated I/O readiness registration to your E28 event loop.
- **Setup:** Extend your own script as `Async-Programming/practice/e29_event_loop_io.py` (standard library only; Rich optional). Add:
  - a `Source` that becomes readable at a stated virtual time (`ready_at`, or `None` for "never"). Its `recv()` returns the data and makes the source empty again; on a source that is not readable it raises `BlockingIOError`, like a non-blocking socket.
  - `add_reader(source, fn)` returning a handle with `cancel()`, and `remove_reader(source)`. A second reader for the same source raises `ValueError`.
  - the lesson's full turn: when nothing is ready, advance the clock to the earlier of the next timer and the next readable time among registered sources; poll every registered source that is readable, earliest-readable first, ties in registration order; then due timers; then run. A cancelled reader is unregistered when its source is next found readable and counted as skipped. A reader that is still registered and whose source is still readable is reported again on the next turn (level-triggered).
  - Use this workload in one test: orders 41, 42, 43 start at 0 ms in that order with `call_soon`; each start spends 1 ms and registers a reader on a source readable 3 ms later; each reader callback reads, removes its reader, and spends 1 ms. Order 43 also sets `call_at(4, ...)` for a log line.
- **Required output:** Resume only after the registered source is ready.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes;
  - a check that no reader callback runs before its source's `ready_at`, and that each runs exactly once;
  - the per-turn trace of the workload above (turn, clock, callbacks run), asserted, plus the time the last reply was checked and each reader's lag;
  - a check that, in one turn, I/O callbacks join the ready queue before timers due at the same moment;
  - a check that the loop waits (advances the clock) instead of spinning when the only work left is a registered source that is not yet readable, and that a reader whose source never becomes readable, with nothing else pending, ends `run()` with a clear error instead of hanging;
  - a check that a cancelled reader never runs, is unregistered, and is counted as skipped, and a check that a reader which forgets `remove_reader` without reading is reported again on the next turn;
  - two or three sentences on why this loop needs no thread per waiting order, and what in your script plays the part of `select`.

## E30 - One blocking callback delays three ready tasks

- **Level:** B. **Home lesson:** [AP 1.6, Non-Blocking I/O and Event Loops](../01-Execution-Techniques/1.6-event-loops-and-non-blocking-io.md)
- **Problem:** Demonstrate a blocking function delaying three ready tasks on one loop.
- **Setup:** Write `Async-Programming/practice/e30_blocking_lag.py` (standard library only; Rich optional), using your E28/E29 loop or a fresh model with the same turn rules. Virtual ms:
  - Before the loop starts (clock 0), `call_soon` queues an `export` callback that does 6 ms of blocking CPU work (a CSV export for the day's orders), as one callback, and readers are registered for orders 41, 42, and 43.
  - Their replies become readable at 2, 3, and 5 ms. Each reader callback costs 2 ms (read, check, remove its reader).
  - Lag = the time a callback starts minus the time it became ready (its source's readable time).
  - Then run the same workload with the export split into three 2 ms callbacks, each scheduling the next with `call_soon`.
  - Optional real check: in `asyncio`, run three tasks that each `await asyncio.sleep(0)` and append to a log, plus one coroutine that calls `time.sleep(0.05)` without awaiting. Assert only the order of the log entries, never a time.
- **Required output:** Event-loop lag trace.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes;
  - for both versions, a trace with one row per turn (turn, clock, callbacks run) and a table of each order's ready time, start time, and lag, all asserted;
  - the worst lag, the export's finish time, and the number of turns for each version, and one sentence on what splitting traded for what;
  - a check that during the single 6 ms callback no other callback ran, even though replies became readable;
  - if you did the optional real check, the asserted order, and one sentence on why the blocking `time.sleep` delayed every ready task rather than just its own;
  - one sentence naming what [AP 3.1](../PLAN.md#ap-31---event-loop-blocking-and-offloading) will offer instead of splitting the work.

<!-- E31: AP 3.1 builder replaces this line -->

<!-- E32: AP 3.1 builder replaces this line -->

## E33 - One workload, five mechanisms

- **Level:** A. **Home lesson:** [AP 1.7, Channels and Communicating Sequential Processes](../01-Execution-Techniques/1.7-channels.md)
- **Problem:** Run one workload with callbacks, futures, coroutines, threads, and channels.
- **Setup:** Write a new script of your own at `Async-Programming/practice/e33_five_mechanisms.py` (standard library only; Rich optional). The workload is the standard order summary request from the technique lessons: step A, the orders-store lookup (send 1 ms, wait 3 ms, check 1 ms; order 99 is "order 99 not found"); then B, the stock check (send 1, wait 2, check 1), and C, the shipping quote (send 1, wait 4, check 1), which both need A and may overlap; then D, building the summary (compute 1 ms), which needs B and C. Make up one small in-memory store (a dict) that all five versions share, so that order 42's summary has fixed contents. Run orders 42 and 99 through five versions:
  1. callbacks with success and error callbacks ([AP 1.1](../01-Execution-Techniques/1.1-callbacks.md));
  2. futures chained with `then`, or Python's `asyncio.Future` ([AP 1.2](../01-Execution-Techniques/1.2-futures-and-promises.md));
  3. coroutines with `async def` / `await` under `asyncio.run` ([AP 1.3](../01-Execution-Techniques/1.3-coroutines-and-async-await.md));
  4. a `ThreadPoolExecutor` with blocking calls ([AP 1.4](../01-Execution-Techniques/1.4-threads-and-thread-pools.md));
  5. three stages joined by bounded channels (`asyncio.Queue(maxsize=2)` with `shutdown()`, or your own channel from [E34](#e34---build-a-three-stage-bounded-channel-pipeline)), where only the sender closes each channel.

  Real waits may use `asyncio.sleep` or `time.sleep` scaled to at most 10 ms per virtual ms. Never assert a time. Use B and C's overlap wherever the mechanism allows it.
- **Required output:** Results plus behavior comparison.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes;
  - an assertion that all five versions produce the identical summary for 42 and the identical "order 99 not found" error for 99, and that each version delivers each outcome exactly once;
  - for 99, an assertion that steps B, C, and D never start in any version;
  - a table with one row per mechanism and three columns. **Ownership**: who holds the outcome and who must read it. **Error path**: how the 99 error travels to the caller, and what happens if nobody reads it. **Cancellation**: what "stop this request" means, and whether the in-flight lookup keeps running;
  - in the channel version, an assertion that no channel ever held more than its capacity, and that every stage stopped because of a close, not because of a hidden flag;
  - two or three sentences naming the version whose error path was easiest to get wrong, with the line in your script where it could go wrong.

## E34 - Build a three-stage bounded channel pipeline

- **Level:** I. **Home lesson:** [AP 1.7, Channels and Communicating Sequential Processes](../01-Execution-Techniques/1.7-channels.md)
- **Problem:** Build a three-stage bounded channel pipeline.
- **Setup:** Write a new script of your own at `Async-Programming/practice/e34_bounded_pipeline.py` (standard library only; Rich optional), without importing the lesson's lab. Build a virtual-clock scheduler (generator-based tasks, as in [AP 0.4](../00-Foundations/0.4-continuations-and-state-machines.md), or your [E12](foundations.md#e12---a-tiny-virtual-clock-with-timer-events) clock) and a `Channel(capacity)` with `send`, `receive`, `try_send` (returns `False` instead of waiting when there is no room), and `close`, following the lesson's operation table and its tie rules (waiting senders and receivers served FIFO; a woken task joins the back of the ready queue). Pipeline: intake (1 ms per order) -> enrich (5 ms per order; order 99 becomes an error result, not a crash) -> pack (2 ms per order), for 12 orders: 41-47, 99, 48-51, with both channels at capacity 2. Then run it a second time with intake using `try_send` and counting rejections instead of waiting.
- **Required output:** Producer block or rejection evidence.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes;
  - an assertion, checked after every scheduler step, that no channel ever holds more than its capacity, and a printed peak per channel;
  - for the waiting run, assertions that all 12 orders complete exactly once and in input order (99 as its error), the time intake first waited, and intake's total waiting time, each worked out by hand first and then asserted;
  - for the `try_send` run, an assertion that accepted + rejected = 12, and the list of rejected orders;
  - checks of the close rules: receivers drain buffered messages after `close` and then get "closed"; a send after `close` raises; a second `close` raises;
  - a forgotten-receiver run (pack stops after 4 orders) in which your scheduler reports a deadlock that names the waiting tasks, instead of hanging;
  - the same forgotten-receiver case on a real `asyncio.Queue(maxsize=2)` (a producer putting 12 orders, a consumer that returns after 4), with the whole run wrapped in `asyncio.timeout` or `asyncio.wait_for` (for example 0.5 s) so the script still exits. Assert that the timeout fired, that nothing raised or reported a deadlock before it, and that the producer was still waiting inside `put`. Then say in one sentence why this refutes "channels remove deadlock risk";
  - one sentence on what would change if both capacities were 0.

<!-- E35: AP 1.8 builder replaces this line -->

<!-- E36: AP 1.10 builder replaces this line -->
