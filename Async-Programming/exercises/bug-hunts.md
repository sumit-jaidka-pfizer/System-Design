# Bug Hunts

Items from the plan's [bug-hunt list](../PLAN.md#additional-bug-hunts) (`B01`-`B24`). Each one starts from a symptom in code adapted from a lesson's lab. Find the fault, show it failing, fix it, and add a check that fails before the fix and passes after it. Each home lesson adds its items here when it is built. Answers are reviewed in a teaching chat, not stored here.

## B01 - A concurrent stock batch runs one order at a time and the heartbeat goes silent

- **Level:** B. **Home lesson:** [AP 1.3, Coroutines and `async/await`](../01-Execution-Techniques/1.3-coroutines-and-async-await.md)
- **Lab:** [coroutine_scheduler.py](../01-Execution-Techniques/labs/coroutine_scheduler.py) (its "A waits; heartbeat task B ticks" table)
- **Problem:** A function is declared `async` but never reaches an asynchronous operation.
- **Setup:** Each stock summary is meant to wait for the stock service while the other orders and a heartbeat (a task that ticks so you can see whether the event loop is free) get their turns. Save this as `Async-Programming/practice/b01_stock_batch.py` and run it:

  ```python
  import asyncio
  import time

  events: list[str] = []


  def fetch_stock(order_id: int) -> str:
      time.sleep(0.05)  # stands in for the stock service client
      return "in stock"


  async def stock_summary(order_id: int) -> str:
      events.append(f"{order_id} start")
      stock = fetch_stock(order_id)
      events.append(f"{order_id} end")
      return f"{order_id}: {stock}"


  async def heartbeat() -> None:
      for _ in range(3):
          events.append("tick")
          await asyncio.sleep(0)


  async def main() -> None:
      beat = asyncio.create_task(heartbeat())
      tasks = [asyncio.create_task(stock_summary(order_id)) for order_id in (42, 99, 43)]
      for task in tasks:
          print(await task)
      await beat
      print(events)


  asyncio.run(main())
  ```

- **Symptom:** every summary prints the right result, but in `events` each order's `start` is followed directly by its own `end`: no other order starts and no heartbeat tick appears inside any order's wait. The batch behaves like a plain loop over the orders.
- **A correct answer contains:**
  - the printed `events` list from the buggy run, and an assertion over it that fails: during at least one order's wait (between its `start` and its `end`), another order starts or the heartbeat ticks;
  - the root-cause line, and one sentence on why `async def` did not make it give up the event loop;
  - a fix that keeps `fetch_stock`'s 50 ms wait but lets the event loop run other tasks during it;
  - the same assertion passing after the fix, plus a check that all three results are still correct;
  - one sentence on how you would spot this kind of call in a code review.

<!-- B02: AP 2.1 builder replaces this line -->

## B03 - Order 42 gets two receipts

- **Level:** I. **Home lesson:** [AP 1.1, Callbacks and Inversion of Control](../01-Execution-Techniques/1.1-callbacks.md)
- **Lab:** [callback_orders.py](../01-Execution-Techniques/labs/callback_orders.py), Part 2 (the once-only guard)
- **Problem:** A callback can be invoked twice. The shipping source retries when its first reply is late, and both replies arrive. The caller wrapped its callbacks in a once-only guard, yet the customer for order 42 is charged on two receipts.
- **Setup:** Save and run this snippet (standard library only):

  ```python
  import heapq

  events, receipts = [], []

  def call_at(due, fn, *args):
      heapq.heappush(events, (due, len(events), fn, args))

  def quote(order_id, on_success, on_error):
      # Shipping source with a retry: the first reply is late, so it asks
      # again, and both replies arrive.
      call_at(4, on_success, "7.50")
      call_at(6, on_success, "7.50")

  def once(fn):
      def guarded(value):
          settled = False
          if settled:
              return
          settled = True
          fn(value)
      return guarded

  def write_receipt(quote):
      receipts.append(f"order 42, shipping {quote}")

  def report(error):
      print("error:", error)

  quote(42, once(write_receipt), once(report))
  while events:
      due, _, fn, args = heapq.heappop(events)
      fn(*args)
  print(receipts)  # two receipts for one order
  ```

- **Required output:** The failing check, the root cause, a fix, and a regression check.
- **A correct answer contains:**
  - an `assert` that fails on the snippet as given, showing two receipts for one order;
  - the line or lines at fault, and why the guard as written can never refuse a call;
  - a second, separate fault in how the guard is applied to the two callbacks, and what goes wrong if the source calls success and then error;
  - a fixed version in which one completion record is shared by both callbacks and is set before calling through;
  - regression checks for "success twice" and "success then error" that fail before the fix and pass after it, with the refused calls recorded rather than silently dropped.

## B04 - A late duplicate reply is accepted after an error

- **Level:** I. **Home lesson:** [AP 1.1, Callbacks and Inversion of Control](../01-Execution-Techniques/1.1-callbacks.md)
- **Lab:** [callback_orders.py](../01-Execution-Techniques/labs/callback_orders.py), Parts 2 and 5 (the once-only guard and errors raised inside a callback)
- **Problem:** An error callback throws before completion state is updated. The store gives up on order 42 at 3 ms and reports a timeout; its real reply still arrives at 5 ms. The lookup was supposed to end as failed, but a receipt is printed and the state says `DONE`. Nobody was ever told about the timeout.
- **Setup:** Save and run this snippet (standard library only):

  ```python
  import heapq

  events, log = [], []
  ALERTS = {"not_found": "order not found"}

  def call_at(due, fn, *args):
      heapq.heappush(events, (due, len(events), fn, args))

  class Lookup:
      def __init__(self):
          self.state = "PENDING"

      def on_success(self, record):
          if self.state != "PENDING":
              return
          log.append(f"receipt: order 42, {record}")
          self.state = "DONE"

      def on_error(self, code):
          if self.state != "PENDING":
              return
          log.append(f"error: {ALERTS[code]}")
          self.state = "FAILED"

  lookup = Lookup()
  call_at(3, lookup.on_error, "timeout")             # the store gives up...
  call_at(5, lookup.on_success, "2 items, packed")   # ...then its reply arrives
  while events:
      due, _, fn, args = heapq.heappop(events)
      try:
          fn(*args)
      except Exception as exc:  # what an event loop does: log it, carry on
          log.append(f"Exception in callback at {due} ms: {exc!r}")
  print(lookup.state)
  print(log)
  ```

- **Required output:** The failing check, the root cause, a fix, and a regression check.
- **A correct answer contains:**
  - an `assert` that fails on the snippet as given, showing the state and log after the run;
  - the trace of what happened at 3 ms and at 5 ms, and the line whose exception left the lookup in the wrong state;
  - the ordering rule the error callback broke, and why the loop catching the exception does not save the lookup;
  - a fixed version in which the first completion is recorded before any work that can fail, and an exception raised while handling it is still reported to the requester;
  - regression checks that fail before the fix and pass after it: the final state is the failed one, no receipt is written, and the later reply is refused and recorded.

<!-- B05: AP 2.5 builder replaces this line -->

<!-- B06: AP 2.3 builder replaces this line -->

<!-- B07: AP 3.6 builder replaces this line -->

## B08 - The packing worker's plans never reach the order book

- **Level:** A. **Home lesson:** [AP 1.5, Processes and Isolation](../01-Execution-Techniques/1.5-processes-and-isolation.md)
- **Lab:** [process_isolation_model.py](../01-Execution-Techniques/labs/process_isolation_model.py), Parts 3 and 4 (who sees the plan, and a record that holds a `Lock`)
- **Problem:** A process worker receives an uncopyable or unsafe shared object.
- **Setup:** This order book worked on a thread pool. Someone moved it to a process pool to use both cores. No plan appeared; while debugging, they found a `TypeError` about the lock and added `__getstate__` and `__setstate__`, two methods that customize pickling: pickle copies whatever `__getstate__` returns (here, everything but the lock), and `__setstate__` rebuilds the copy on the other side (here, with a brand-new `Lock`). Save it as `Async-Programming/practice/b08_order_book.py` and run it:

  ```python
  import threading
  from concurrent.futures import ProcessPoolExecutor


  class OrderBook:
      def __init__(self):
          self.lock = threading.Lock()
          self.records = {41: {"items": 1}, 42: {"items": 2}, 43: {"items": 3}}

      def __getstate__(self):  # added after finding a TypeError about the lock
          state = self.__dict__.copy()
          del state["lock"]
          return state

      def __setstate__(self, state):
          self.__dict__.update(state)
          self.lock = threading.Lock()


  def add_plan(book, order_id):
      with book.lock:
          items = book.records[order_id]["items"]
          book.records[order_id]["plan"] = (items + 1) // 2


  if __name__ == "__main__":
      book = OrderBook()
      with ProcessPoolExecutor(max_workers=2) as pool:
          for order_id in book.records:
              pool.submit(add_plan, book, order_id)
      print({order_id: r.get("plan") for order_id, r in book.records.items()})
  ```

- **Symptom:** it prints `{41: None, 42: None, 43: None}` and exits 0. Before the two methods were added, the same plans never appeared either, and no error was printed.
- **A correct answer contains:**
  - an assertion over the caller's `book.records` that fails on the buggy script (every order must end with its plan: 1, 1, and 2 boxes);
  - the original failure: remove the two methods, keep each future, and show the exception its `.result()` raises; one sentence on why the script printed nothing about it;
  - the root-cause lines, and one or two sentences on what each worker's `book` and `lock` actually are, and why the lock no longer protected anything;
  - a fix in which the job receives only the data it needs, returns its plan, and the caller writes every plan into its own records (no lock crosses the process boundary);
  - the same assertion passing after the fix, plus a check that each submitted job's pickled arguments are smaller than the pickled `OrderBook`;
  - one sentence on how to spot this in a code review: what in a function's arguments tells you it was written for threads.

<!-- B09: AP 2.6 builder replaces this line -->

<!-- B10: AP 2.6 builder replaces this line -->

<!-- B11: AP 2.6 builder replaces this line -->

<!-- B12: AP 2.6 builder replaces this line -->

<!-- B13: AP 3.5 builder replaces this line -->

<!-- B14: AP 3.5 builder replaces this line -->

<!-- B15: AP 2.4 builder replaces this line -->

<!-- B16: AP 2.4 builder replaces this line -->

<!-- B17: AP 2.8 builder replaces this line -->

<!-- B18: AP 2.8 builder replaces this line -->

<!-- B19: AP 2.7 builder replaces this line -->

<!-- B20: AP 3.6 builder replaces this line -->

<!-- B21: AP 2.9 builder replaces this line -->

<!-- B22: AP 2.9 builder replaces this line -->

<!-- B23: AP 3.2 builder replaces this line -->

<!-- B24: AP 3.5 builder replaces this line -->
