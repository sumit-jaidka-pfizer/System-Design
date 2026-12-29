# Correctness Exercises

Items from Sections [10.4](../PLAN.md#104-coordination-and-shared-state) and [10.5](../PLAN.md#105-cancellation-failure-and-cleanup) of the plan (`E37`-`E60`). Each home lesson adds its items here when it is built. Every item gives the problem, the required output, and what a correct answer must contain. Answers are reviewed in a teaching chat, not stored here. Coding items ask for a script of your own under `Async-Programming/practice/` whose `assert` checks make it exit 0 only when it is correct.

<!-- E37: AP 2.5 builder replaces this line -->

<!-- E38: AP 2.5 builder replaces this line -->

<!-- E39: AP 2.5 builder replaces this line -->

<!-- E40: AP 2.6 builder replaces this line -->

<!-- E41: AP 2.6 builder replaces this line -->

<!-- E42: AP 2.5 builder replaces this line -->

<!-- E43: AP 2.5 builder replaces this line -->

<!-- E44: AP 2.5 builder replaces this line -->

<!-- E45: AP 2.2 builder replaces this line -->

<!-- E46: AP 1.8 builder replaces this line -->

<!-- E47: AP 2.6 builder replaces this line -->

## E48 - Shared stock table or a stock-owner task

- **Level:** A. **Home lesson:** [AP 1.7, Channels and Communicating Sequential Processes](../01-Execution-Techniques/1.7-channels.md)
- **Problem:** Move work between shared-memory and message-passing designs and compare.
- **Setup:** The orders service keeps a stock table: 5,000 product IDs, each with a count of units left. Four enrich workers each reserve stock for incoming orders (an order reserves 1-3 products, 1 unit each) and must never take a count below 0. Compare three designs:
  1. **Shared memory:** four threads ([AP 1.4](../01-Execution-Techniques/1.4-threads-and-thread-pools.md)) update one shared dict directly, and nothing is agreed beyond "be careful";
  2. **Message passing in one process:** one stock-owner task holds the dict. Workers send it `reserve(order_id, product_ids)` messages on a bounded channel (capacity 8), each carrying a reply channel of capacity 1, and nobody else touches the dict;
  3. **Message passing across processes:** the same owner in a separate process ([AP 1.5](../01-Execution-Techniques/1.5-processes-and-isolation.md)), so every request and reply is serialized and copied.

  A request message is about 200 bytes. A worker that also needs a full stock snapshot for a report would copy all 5,000 entries. For the failure rows, assume: a worker crashes halfway through reserving an order's three products; the owner task raises an exception on a bad product ID; the owner process is killed. You may measure copy cost locally with `pickle.dumps` (label it as a local observation with host and Python version) or reason from AP 1.5's numbers.
- **Required output:** Copy cost, ownership, and failure matrix.
- **A correct answer contains:**
  - a matrix with one column per design and rows for: copy cost per request and for a snapshot (none, a reference, or a serialized copy, with a size or measured figure); who may read and change each count; where "never below 0" is enforced; what a waiting worker holds; and the outcome of each of the three stated failures (a partial reservation, a stuck or failed reply, lost or kept state);
  - for design 1, the exact interleaving of two workers that takes a count below 0, step by step, and the minimum rule that would prevent it, named but not built ([AP 2.5](../PLAN.md#ap-25---shared-state-races-and-synchronization) covers it);
  - for design 2, the close and ownership rules for the request channel and the reply channels (who sends, who receives, who closes), and what a worker sees if the owner has stopped;
  - one case where design 2 deadlocks or stalls even though it has no lock, and how you would detect it;
  - the throughput limit design 2 introduces (one owner serves every request), as a formula with every variable explained, and one change that removes it without going back to shared state;
  - a recommendation for this service with one piece of evidence that would make you change it.

<!-- E49: AP 2.3 builder replaces this line -->

<!-- E50: AP 2.3 builder replaces this line -->

<!-- E51: AP 2.3 builder replaces this line -->

<!-- E52: AP 2.4 builder replaces this line -->

<!-- E53: AP 2.9 builder replaces this line -->

<!-- E54: AP 2.9 builder replaces this line -->

<!-- E55: AP 2.4 builder replaces this line -->

<!-- E56: AP 2.1 builder replaces this line -->

<!-- E57: AP 2.2 builder replaces this line -->

<!-- E58: AP 2.4 builder replaces this line -->

<!-- E59: AP 2.8 builder replaces this line -->

<!-- E60: AP 2.8 builder replaces this line -->
