# Performance Exercises

Items from Sections [10.6](../PLAN.md#106-backpressure-queues-and-patterns) and [10.7](../PLAN.md#107-performance-overload-and-observability) of the plan (`E61`-`E84`). Each home lesson adds its items here when it is built. Every item gives the problem, the required output, and what a correct answer must contain. Answers are reviewed in a teaching chat, not stored here. Coding items ask for a script of your own under `Async-Programming/practice/` whose `assert` checks make it exit 0 only when it is correct.

<!-- E61: AP 2.7 builder replaces this line -->

<!-- E62: AP 2.7 builder replaces this line -->

## E63 - Build a producer/consumer worker pool

- **Level:** B. **Home lesson:** [AP 1.7, Channels and Communicating Sequential Processes](../01-Execution-Techniques/1.7-channels.md)
- **Problem:** Build a producer/consumer worker pool.
- **Setup:** Write a new script of your own at `Async-Programming/practice/e63_worker_pool.py` (standard library only; Rich optional), on a virtual clock (your [E34](mechanisms.md#e34---build-a-three-stage-bounded-channel-pipeline) scheduler and channel, or a fresh one with the same rules). One producer offers 20 orders, one per ms from 0 ms (IDs 101-120, with 99 as the 10th order instead of 110), into a work channel of capacity 4 using `try_send`. An order that does not fit is **rejected** and counted; it is not retried. Three worker tasks receive from the channel. Each spends 5 ms per order and records it as completed. Order 99 makes the worker's handler raise at the end of its 5 ms; the worker must catch it, record the order as completed with an error, and carry on. When the producer has offered all 20 orders, it closes the channel, and the workers drain it and stop. Definitions: an order is **offered** when the producer tries to send it; it is **admitted** when `try_send` accepts it into the channel, and **rejected** when it does not fit. An admitted order is **in progress** while it sits in the channel or a worker is handling it, and **completed** once a worker has recorded it.
- **Required output:** Correct admitted/completed balance.
- **A correct answer contains:**
  - the script, which uses `assert` and exits 0 only when every check passes;
  - assertions after every scheduler step that offered == admitted + rejected, that admitted == completed + in progress, and that the channel never holds more than 4;
  - at the end, assertions that offered is 20, in progress is 0, completed == admitted, completed + rejected is 20, every offered ID appears in exactly one of the completed or rejected lists, and 99 appears once, as an error;
  - the rejected IDs and each worker's count of completed orders, worked out by hand first and then asserted, with your tie rule stated;
  - a second run where one worker crashes (stops without catching) on order 99, showing which balance check fails or which order is stranded, and the one-line fix;
  - one sentence on what the rejections tell you about the pool's throughput compared with the arrival rate, using $\lambda$ and the pool's service rate.

<!-- E64: AP 2.7 builder replaces this line -->

<!-- E65: AP 3.7 builder replaces this line -->

<!-- E66: AP 3.7 builder replaces this line -->

<!-- E67: AP 3.7 builder replaces this line -->

<!-- E68: AP 3.7 builder replaces this line -->

<!-- E69: AP 2.7 builder replaces this line -->

<!-- E70: AP 3.2 builder replaces this line -->

<!-- E71: AP 3.3 builder replaces this line -->

<!-- E72: AP 3.3 builder replaces this line -->

## E73 - Little's Law for a shipping-quote service

- **Level:** B. **Home lesson:** [AP 0.5, Timelines, Critical Paths, and Queue Cost](../00-Foundations/0.5-timelines-critical-paths-and-queues.md)
- **Problem:** Use Little's Law on a stable queue and verify units.
- **Setup:** A shipping-quote service has 4 workers, and each quote holds a worker for a service time of 20 ms. Over one hour, requests arrived at an average of 120 per second, and the mean response time, queue delay included, was 25 ms. Assume the queue was stable over that hour.
  1. Find the average number of requests in the service.
  2. Split that number into requests being served and requests waiting.
  3. On another day, also with a stable queue, the dashboard shows an average of 9 requests in the service, with arrivals still at 120 per second; the service time may have changed. Find that day's mean response time.
  4. A teammate writes "L = 120 x 25 = 3,000 requests". Explain the mistake.
  5. Check that the first hour's queue was stable, and find the arrival rate at which it would stop being stable.
- **Required output:** Calculation with `items`, `items/time`, and `time`.
- **A correct answer contains:**
  - the arrival rate and the response time converted to the same time unit before multiplying, with the conversion shown;
  - every quantity written with its unit (requests, requests per ms or per second, ms or seconds), and the unit check $\text{items/time} \times \text{time} = \text{items}$;
  - the served and waiting parts, each from Little's Law applied to that part, adding up to the total;
  - the mean response time for part 3 from $W = L / \lambda$, with its unit;
  - the teammate's unit mismatch named, and the corrected value;
  - the utilization, the stability check, and the arrival rate at which utilization reaches 1, in requests per second.

## E74 - Segmented timeline for six requests

- **Level:** B. **Home lesson:** [AP 0.5, Timelines, Critical Paths, and Queue Cost](../00-Foundations/0.5-timelines-critical-paths-and-queues.md)
- **Problem:** Compare service time, queue time, and end-to-end latency.
- **Setup:** Two workers serve one first-come, first-served line. A request holds its worker for its whole service time. A free worker takes the request at the front of the line; if both workers are free, worker 1 takes it. Requests that arrive at the same time join the line in the order listed. Here end-to-end latency means response time: from arrival until done.
  - r1 arrives at 0 ms and needs 6 ms of service.
  - r2 arrives at 1 ms and needs 3 ms.
  - r3 arrives at 2 ms and needs 4 ms.
  - r4 arrives at 2 ms and needs 2 ms.
  - r5 arrives at 7 ms and needs 5 ms.
  - r6 arrives at 9 ms and needs 1 ms.
- **Required output:** Segmented request timeline.
- **A correct answer contains:**
  - one line per request on a shared time scale, split into its queue and service segments, with the worker that served it;
  - a table of arrival, start, finish, queue time, service time, and response time, with a check that queue time plus service time equals response time on every row;
  - the request with the largest queue time, and why it waited;
  - the mean response time, and the share of it that was queue time;
  - one change (to the workers, the line, or the arrivals), and which segments it can shorten and which it cannot.

<!-- E75: AP 3.3 builder replaces this line -->

<!-- E76: AP 3.2 builder replaces this line -->

<!-- E77: AP 3.2 builder replaces this line -->

<!-- E78: AP 3.2 builder replaces this line -->

<!-- E79: AP 3.1 builder replaces this line -->

<!-- E80: AP 3.4 builder replaces this line -->

<!-- E81: AP 2.6 builder replaces this line -->

<!-- E82: AP 3.2 builder replaces this line -->

<!-- E83: AP 3.4 builder replaces this line -->

<!-- E84: AP 3.6 builder replaces this line -->
