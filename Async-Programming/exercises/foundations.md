# Foundations Exercises

Items from [Section 10.1 of the plan](../PLAN.md#101-foundations-and-timelines) (`E01`-`E12`). Each home lesson adds its items here when it is built. Every item gives the problem, the required output, and what a correct answer must contain. Answers are reviewed in a teaching chat, not stored here.

## E01 - Timeline of an order request

- **Level:** B. **Home lesson:** [AP 0.1, One Operation Over Time](../00-Foundations/0.1-one-operation-over-time.md)
- **Problem:** Draw the timeline of an order request that performs lookup, payment wait, and receipt write.
- **Setup:** The request (1) looks up the order in the orders store and waits for its reply, (2) asks the payment service to charge the card and waits for its answer, which may be "declined", and (3) writes a receipt to the receipt store and waits for it to confirm, then completes with the receipt number. Use your own costs, or 1 ms for each instruction you include and waits of 5 ms (orders store), 200 ms (payment service), and 10 ms (receipt store).
- **Required output:** States, waits, and completion points.
- **A correct answer contains:**
  - every step in order, labelled as an instruction or a wait, with the dependency each wait is on;
  - the operation's state between steps (which step comes next), and a resume point after each wait;
  - the completion point when the payment succeeds, and the error completion when it is declined;
  - each side effect, marked at the point where someone outside the operation can first observe it;
  - for the declined path, which steps ran and which side effects remain;
  - the costs or ordering the timeline assumes.

## E02 - Sort ten statements

- **Level:** B. **Home lesson:** [AP 0.2, Sequence, Concurrency, and Parallelism](../00-Foundations/0.2-sequence-concurrency-parallelism.md)
- **Problem:** Classify ten statements as blocking, non-blocking, synchronous, asynchronous, concurrent, or parallel.
- **Setup:** Use the word-pair table in Section 2 of the lesson. More than one word can fit a statement, and a statement may not say enough to settle a word.
  1. A clerk stays on the phone until the warehouse answers.
  2. A call to the payment service returns "pending" at once. The answer arrives later, when the service runs a function the caller handed over.
  3. A program checks an inbox for a reply. The check returns "nothing yet" at once, and the program checks again later.
  4. One worker has sent three requests. It is checking the first reply while the other two haven't arrived.
  5. Two cores each calculate the tax on a different order in the same millisecond.
  6. One worker switches between two packing plans every millisecond.
  7. Two workers, each with its own core, are each stuck inside a call to the orders store at the same moment.
  8. A function adds up an order's prices for 4 ms and returns the total.
  9. One large photo is cut into four pieces, and four cores each resize one piece at the same time.
  10. A worker can put a lookup down while it waits, but the program starts each lookup only after the previous one is done.
- **Required output:** Classification plus one sentence per borderline case.
- **A correct answer contains:**
  - for each statement, every word it supports and what the word applies to: one call, one operation's outcome, several jobs, or one instant;
  - for each borderline statement, which word is in doubt and the missing fact or definition that would settle it;
  - no word justified only by another one, such as "asynchronous, so it is parallel".

## E03 - Trace two tasks that yield

- **Level:** B. **Home lesson:** [AP 0.2, Sequence, Concurrency, and Parallelism](../00-Foundations/0.2-sequence-concurrency-parallelism.md)
- **Problem:** Trace two tasks when one yields twice and the other yields once.
- **Setup:** A **task** is a job the scheduler can put down and pick up. To **yield** is to give up the worker voluntarily while still being ready to continue. There is one worker. Ready tasks stand in a line: the scheduler takes the task at the front, and a task that yields goes to the back. A task runs until it yields or ends. The line starts as A, B.
  - Task A: print `A1`, yield, print `A2`, yield, print `A3`, end.
  - Task B: print `B1`, yield, print `B2`, end.
- **Required output:** Exact scheduler trace.
- **A correct answer contains:**
  - one row per turn: which task runs, what it prints, whether it yields or ends, and the line afterwards;
  - the full printed order;
  - a second trace in which A never yields, and one sentence on what that changes for B;
  - one sentence on whether either trace is parallel, based on the trace.

## E04 - Where the caller moves on versus where a side effect commits

- **Level:** B. **Home lesson:** [AP 0.1, One Operation Over Time](../00-Foundations/0.1-one-operation-over-time.md)
- **Problem:** Mark where a caller can move on versus where the side effect has committed.
- **Setup:** Cancelling order 42 takes three steps. A change has **committed** when the system that holds it has saved it, so that others can rely on it.
  1. Check that the order can be cancelled: an instruction, 1 ms.
  2. Ask the orders store to mark the order cancelled, and wait for its confirmation, which arrives 10 ms after the request. Treat the cancellation as committed when the store confirms.
  3. Send a refund request to the payment service (an instruction, 1 ms), then complete with the result "cancelled" without waiting for a reply. The payment service commits the refund 200 ms after the request is sent.
- **Required output:** Annotated operation timeline.
- **A correct answer contains:**
  - the same step times annotated twice: once for a caller using the eager sequence, once for a caller using call/wait/resume;
  - for each caller, the point at which it may move on, and the operation's completion point;
  - the commit point of each side effect (the cancellation and the refund), placed relative to the completion point;
  - one sentence on what a caller that has received "cancelled" can and cannot assume about the refund;
  - any costs you changed.

## E05 - Overlapping waits on one thread

- **Level:** B. **Home lesson:** [AP 0.2, Sequence, Concurrency, and Parallelism](../00-Foundations/0.2-sequence-concurrency-parallelism.md)
- **Problem:** Create a trace that overlaps waits on one thread.
- **Setup:** A **thread** is one sequence of work inside a program; here it is the only worker. Three calls are ready at 0 ms. Each one sends a request (1 ms), waits, then checks the reply (1 ms). The waits are 6 ms for the orders store, 2 ms for the stock service, and 4 ms for the shipping service. You choose the order in which the requests are sent.
- **Required output:** Concurrent but not parallel trace.
- **A correct answer contains:**
  - one line per call, using the lab's marks, with a time scale;
  - at least one millisecond in which two or more calls are waiting, pointed out;
  - never more than one digit in a column, and the reason that must be true here;
  - when each call is done, compared with running the same calls one at a time in the same order;
  - the order you chose, and the rule for which ready call goes first.

## E06 - Parallel without a faster operation

- **Level:** B. **Home lesson:** [AP 0.2, Sequence, Concurrency, and Parallelism](../00-Foundations/0.2-sequence-concurrency-parallelism.md)
- **Problem:** Create a parallel trace that does not reduce one operation's latency. **Latency** is the time from an operation's start until it is done.
- **Setup:** Order 42 needs three computing steps: check the items (2 ms), then compute the packing plan (4 ms), then make the label (1 ms). Each step needs the previous step's result. There are two workers, each with its own core. You may add other orders with any steps you like.
- **Required output:** Parallel trace plus explanation.
- **A correct answer contains:**
  - a trace with at least one millisecond in which both workers are running;
  - order 42's latency in that trace and on one worker with nothing else to do;
  - why the second worker didn't change order 42's latency, based on its steps;
  - what the second worker did improve, if anything;
  - one change to order 42's steps that would let a second worker reduce its latency.

## E07 - Dependency graph for an order-status screen

- **Level:** B. **Home lesson:** [AP 0.5, Timelines, Critical Paths, and Queue Cost](../00-Foundations/0.5-timelines-critical-paths-and-queues.md)
- **Problem:** Build a dependency DAG for retrieving an order, its stock, and a shipment quote.
- **Setup:** The order-status screen for order 42 uses five steps. Each step can start only when every result it needs has arrived.
  - O: read the order record from the orders store. It returns the item list and the delivery address.
  - S: ask the stock service which warehouse can ship the items. It needs the item list.
  - Q: ask the shipping service for a quote. It needs the delivery address and the warehouse that S picked.
  - P: read the customer's saved display preferences. It needs only the customer ID, which the request already carries.
  - R: render the screen from the results of O, S, Q, and P.
- **Required output:** DAG and valid topological order.
- **A correct answer contains:**
  - the nodes and edges, with each edge labelled by the result it carries;
  - a check that the graph has no cycle, and the method you used;
  - one valid topological order, checked edge by edge;
  - one invalid order and the edge it breaks;
  - how many valid orders exist, with your reasoning;
  - which steps could be in progress at the same time if there were enough slots.

## E08 - Critical path of the order-status screen

- **Level:** I. **Home lesson:** [AP 0.5, Timelines, Critical Paths, and Queue Cost](../00-Foundations/0.5-timelines-critical-paths-and-queues.md)
- **Problem:** Compute the critical path for the same DAG with changed dependency costs.
- **Setup:** Use your DAG from E07 with these costs on the virtual clock: O 4 ms, S 3 ms, Q 7 ms, P 9 ms, and R 1 ms. Each step holds one slot for its whole cost, its own wait included, and starting a step costs nothing. Then the preferences store slows down, and P takes 16 ms; the other costs stay the same.
- **Required output:** Critical path and lower bound.
- **A correct answer contains:**
  - for the first costs, each step's earliest start, earliest finish, latest start, and slack, and the critical path with its length;
  - the serial time, and the lower bound for one request with 1 slot, 2 slots, and enough slots, each worked out as $\max(T_{critical}, W/N)$;
  - the same results after P slows to 16 ms, and which steps moved onto or off the critical path;
  - for the first costs, the one step whose speedup can shorten the request the most, and how far it can shrink before another path becomes critical;
  - one check of your numbers, such as a 2-slot trace that reaches the bound.

## E09 - One batch, three ways to run it

- **Level:** B. **Home lesson:** [AP 0.3, Workload Shapes](../00-Foundations/0.3-cpu-io-and-mixed-work.md)
- **Problem:** Predict the elapsed batch time for serial, four-concurrent, and four-parallel execution of the same four jobs.
- **Setup:** Four shipping-quote jobs, Q1 to Q4, are all ready at 0 ms, in that order. Each one sends a request to the shipping service (1 ms of CPU work), waits 4 ms for the reply, then computes the quote (3 ms of CPU work). The shipping service answers any number of requests at once, so a wait needs nothing here. Switching costs nothing. Use the virtual clock and the trace marks of AP 0.3's lab.
  - **Serial:** one worker keeps each job, through its wait, until it is done, then starts the next.
  - **Four-concurrent:** one worker, with all four jobs in progress, under AP 0.3's overlap rules: a job gives up the worker at the end of every step; a free worker takes the job that has been in line longest; a reply that arrives as a step ends gets in line first.
  - **Four-parallel:** four workers, each with its own core, each keeping one job from start to done.
- **Required output:** Three calculations with assumptions.
- **A correct answer contains:**
  - the batch time of each run, with the arithmetic that gives it;
  - a trace of the four-concurrent run, one line per job, with any millisecond in which the worker has nothing to run pointed out;
  - each run's floor terms from AP 0.3 and its floor, and, for any run whose batch time is above its floor, the reason;
  - the assumptions each calculation relies on, such as how many cores there are, what a wait needs, and what switching costs;
  - one assumption that, if it changed, would change the four-concurrent result, and in which direction.

## E10 - Choose a fix for a mixed workload card

- **Level:** I. **Home lesson:** [AP 0.3, Workload Shapes](../00-Foundations/0.3-cpu-io-and-mixed-work.md)
- **Problem:** Classify a mixed workload card as wait-, CPU-, or contention-dominated, and choose overlap, more CPU workers, less contention, or a split pipeline.
- **Setup:** An invoice batch has 12 operations, all ready at 0 ms. Each operation, in order: send a request to the orders store (1 ms of CPU work); wait 10 ms for the reply (the store answers any number of requests at once); render the invoice (6 ms of CPU work); take the next invoice number (1 ms of CPU work while holding the invoice-number lock, which has 1 slot). The machine has 4 cores. Today one worker on one core runs the batch under AP 0.3's overlap rules, like a runtime that overlaps waits but runs one CPU step at a time, with a start limit of 4. Switching costs nothing, and a job in line for the lock holds no worker. The team can make one change:
  - **A. More in progress:** raise the start limit to 12. Nothing else changes.
  - **B. More CPU workers:** 4 workers, each on its own core, each keeping its operation through its wait (AP 0.3's sequential rule), like ordinary threads that sit through each wait. There is no start limit.
  - **C. Less contention:** split the invoice-number lock into two stripes, one for odd and one for even invoice numbers. Nothing else changes.
  - **D. Split pipeline:** stage 1 is today's overlapping worker, doing only the sends and waits, with no start limit. A queue that costs nothing passes each reply to stage 2, where 3 CPU workers, each on its own core, render and number the invoices.
- **Required output:** Choice matrix and rejection of alternatives.
- **A correct answer contains:**
  - each operation's CPU, wait, and lock-hold time, and why the card counts as mixed;
  - today's floor terms (cores, the lock, the start limit, and the longest operation), today's floor, and which limit dominates today: waits, cores, or contention;
  - a matrix with one row per option: what it changes, its floor terms, its floor, and its bottleneck;
  - your choice, and the bottleneck that would come next after it;
  - a numeric reason for rejecting each of the other three options;
  - one sentence on why the real batch time may sit above your chosen option's floor;
  - one assumption that, if it changed, would change your choice.

## E11 - Rewrite a three-await order quote as states and continuations

- **Level:** I. **Home lesson:** [AP 0.4, Continuations and State Machines](../00-Foundations/0.4-continuations-and-state-machines.md)
- **Problem:** Rewrite a three-await function into explicit states and continuations.
- **Setup:** The pseudocode function below asks three dependencies in turn, then builds a summary. Each `await` is a suspension point, every call is non-blocking, and one worker runs every step. A check runs straight on into the next send, with no pause in between.

  ```text
  async function quote_order(order_id):
      record = await orders_store.get(order_id)       # send 1 ms, store wait 3 ms
      if record is missing:                           # check the record: 1 ms
          return error "order <id> not found"
      stock = await stock_service.check(order_id)     # send 1 ms, stock wait 2 ms
      if stock is "out of stock":                     # check the stock reply: 1 ms
          return error "order <id> out of stock"
      quote = await shipping_service.quote(order_id)  # send 1 ms, shipping wait 4 ms
      return build_summary(record, stock, quote)      # check the quote 1 ms, then build 1 ms
  ```

  A diagram or a table is enough. If you write code, write your own script at `Async-Programming/practice/e11_quote_order_states.py`, using only the standard library, and `assert` that your state machine and your continuation version give the same outcome and done time for an order that succeeds and for each error path.
- **Required output:** State machine code or diagram.
- **A correct answer contains:**
  - the list of states: a start state, one waiting state for each `await`, and a done state whose outcome is a result or an error;
  - the transition table: every allowed (state, event) pair, with the action it runs, that action's cost in ms, and the next state;
  - for each waiting state, the values it must save, and for each value, the later step that needs it (nothing that no later step uses);
  - both error paths, and which requests are never sent when each one is taken;
  - the same function as continuation functions: what each continuation does and which values it keeps;
  - two events your table refuses, and what a refused event must leave unchanged;
  - one order's time from start to done when it runs alone and nothing fails, worked out from your table.

## E12 - A tiny virtual clock with timer events

- **Level:** I. **Home lesson:** [AP 0.4, Continuations and State Machines](../00-Foundations/0.4-continuations-and-state-machines.md)
- **Problem:** Implement a tiny virtual clock that can schedule timer events and advance to the next event.
- **Setup:** Write a new script of your own at `Async-Programming/practice/e12_virtual_clock.py` (create the folder if it is not there), using only the standard library (Rich is optional). Times are whole virtual milliseconds, and nothing sleeps for real. Build a `VirtualClock` class with:
  - `now()`: the current virtual time. A new clock starts at 0.
  - `call_at(when_ms, fn)`: schedule `fn` to run at `when_ms`. Raise `ValueError` if `when_ms` is earlier than `now()`.
  - `call_later(delay_ms, fn)`: the same as `call_at(now() + delay_ms, fn)`. Raise `ValueError` for a negative delay.
  - `advance_to_next()`: move the clock to the earliest due event, run exactly that one event, and return its due time. If nothing is scheduled, return `None` and leave the clock where it is.
  - `run_until_idle(max_events=1000)`: call `advance_to_next()` until nothing is scheduled, and return how many events ran. Raise `RuntimeError` instead of running event number `max_events + 1`.
  - The tie rule: events due at the same time run in the order they were scheduled. Running an event takes no virtual time, and an event may schedule more events, including at the current time.
- **Required output:** Tested clock API.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes;
  - a check that events scheduled out of order run in due-time order, and that `now()` equals each event's due time while it runs;
  - a check of the tie rule, including an event scheduled for the current time from inside another event (it runs after the events that were already due then);
  - a check that `call_later` inside an event counts from that event's due time;
  - checks that a time in the past and a negative delay raise `ValueError` and leave the scheduled events unchanged;
  - checks that `advance_to_next()` with nothing scheduled returns `None` without moving the clock, and that an event which keeps rescheduling itself makes `run_until_idle` raise `RuntimeError` at the cap;
  - one or two sentences naming the data structure that finds the earliest event, and how it keeps the tie rule.
