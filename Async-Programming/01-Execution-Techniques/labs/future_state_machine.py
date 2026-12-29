r"""Polling vs registered completion: a minimal Future, settled once by its producer.

A minimal Future is a state machine (PENDING -> FULFILLED, REJECTED, or
CANCELLED, settled exactly once). Only its Resolver, held by the producer, can
fulfill or reject it; consumers hold the Future and can only read it, subscribe
callbacks, chain derived futures with then(), or cancel it. Callbacks always
run later, from the ready queue (drained before the next timer event, as in
AP 1.1 and AP 1.6), never inside the settle call.

The lab compares two consumers of the same lookups (standard order workload,
step A only: send 1 ms, store wait 3 ms, check 1 ms): one polls done() every p
ms, the other registers a callback. It also prints each future's transitions in
six scenarios (fulfilled, rejected, cancelled, no producer, settle twice, three
values pushed into one future), a then() chain for orders 42 and 99 with error
mapping, and who owns each error at the end of a run.

Both: a deterministic model on a virtual clock, plus a short local observation
of Python's real asyncio.Future and concurrent.futures.Future (no threads, no
sleeps), which asserts only behavior the APIs guarantee on every run.

Run from the workspace root on Windows:
    .\.venv\Scripts\python.exe .\Async-Programming\01-Execution-Techniques\labs\future_state_machine.py
"""

import asyncio
import concurrent.futures
import gc
import heapq
import logging
import math
import platform
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial

from rich.console import Console
from rich.table import Table

SEND_MS = 1
STORE_WAIT_MS = 3
CHECK_MS = 1
ORDERS_STORE = {42: "2 items, packed", 43: "3 items, packed"}
LOOKUP_MS = SEND_MS + STORE_WAIT_MS + CHECK_MS
POLL_PERIODS_MS = (1, 2, 4)
BATCH_POLL_MS = 2
BATCH_STARTS = ((42, 0), (99, 1), (43, 2))
LATE_CALLBACK_AT_MS = 7
CANCEL_AT_MS = 2
DUPLICATE_AT_MS = 6
STOCK_UPDATES = ((2, 5), (4, 4), (6, 3))  # (ms, units left in stock)
MAX_EVENTS = 200

PENDING, FULFILLED, REJECTED, CANCELLED = "PENDING", "FULFILLED", "REJECTED", "CANCELLED"
# Loop rules: AP 1.6's turns (due timers join the back of the ready queue; callbacks queued during a turn run
# next turn). Model tie rule for timers due at the same ms: producer steps before polls, then in the order added.
PRODUCER, POLL = 0, 1


class InvalidStateError(Exception):
    """A settle, result(), or exception() call that the future's current state does not allow."""


class Cancelled(Exception):
    """Raised by result() or exception() on a cancelled future."""


class LookupFailed(Exception):
    """The producer's error: the orders store has no such order."""


class NotFound(Exception):
    """The domain error that the order screen understands."""


@dataclass
class Loop:
    """A virtual clock, a FIFO ready queue for call_soon, and a timer queue, run in AP 1.6's loop turns."""

    now: int = 0
    ready: deque[Callable[[], None]] = field(default_factory=deque)
    queue: list[tuple[int, int, int, Callable[[], None]]] = field(default_factory=list)
    added: int = 0
    events_run: int = 0
    timers_run: int = 0
    ready_runs: int = 0
    settling: int = 0
    futures: list[Future] = field(default_factory=list)

    def call_at(self, due_ms: int, fn: Callable[[], None], priority: int = PRODUCER) -> None:
        assert due_ms >= self.now, "the clock never runs backwards"
        heapq.heappush(self.queue, (due_ms, priority, self.added, fn))
        self.added += 1

    def call_soon(self, fn: Callable[[], None]) -> None:
        self.ready.append(fn)

    def run(self) -> None:
        """AP 1.6's turn rules (no I/O here): don't wait if the ready queue has work, else jump the clock to the
        next timer; due timers join the back of the ready queue; run only what is queued at the start of the
        turn, so anything call_soon'ed during the turn waits for the next turn."""
        while self.ready or self.queue:
            if not self.ready:
                self.now = max(self.now, self.queue[0][0])
            while self.queue and self.queue[0][0] <= self.now:
                *_, fn = heapq.heappop(self.queue)
                self.ready.append(partial(self._count_timer, fn))
            for _ in range(len(self.ready)):
                fn = self.ready.popleft()
                self.events_run += 1
                assert self.events_run <= MAX_EVENTS, "the model did not finish"
                fn()
        self.ready_runs = self.events_run - self.timers_run

    def _count_timer(self, fn: Callable[[], None]) -> None:
        self.timers_run += 1
        fn()

    def unobserved(self) -> list[Future]:
        return [f for f in self.futures if f.state == REJECTED and not f.observed]


class Future:
    """The consumer's handle to one future completion. It has no public way to settle itself."""

    def __init__(self, loop: Loop, name: str) -> None:
        self.loop, self.name = loop, name
        self.state = PENDING
        self.value: object = None
        self.error: Exception | None = None
        self.transitions: list[tuple[int, str]] = [(loop.now, PENDING)]
        self.callbacks: list[Callable[[Future], None]] = []
        self.callback_runs: list[int] = []
        self.done_checks = 0
        self.observed = False
        loop.futures.append(self)

    # Consumer API
    def done(self) -> bool:
        self.done_checks += 1
        return self.state != PENDING

    def cancelled(self) -> bool:
        return self.state == CANCELLED

    def result(self) -> object:
        if self.state == PENDING:
            raise InvalidStateError(f"{self.name} is still pending")
        if self.state == CANCELLED:
            raise Cancelled(self.name)
        if self.state == REJECTED:
            self.observed = True
            raise self.error
        return self.value

    def exception(self) -> Exception | None:
        if self.state == PENDING:
            raise InvalidStateError(f"{self.name} is still pending")
        if self.state == CANCELLED:
            raise Cancelled(self.name)
        self.observed = True
        return self.error

    def add_done_callback(self, fn: Callable[[Future], None]) -> None:
        if self.state == PENDING:
            self.callbacks.append(fn)
        else:
            self._schedule(fn)

    def cancel(self) -> bool:
        if self.state != PENDING:
            return False
        self._settle(CANCELLED)
        return True

    def then(self, on_fulfilled: Callable | None = None, on_rejected: Callable | None = None,
             name: str = "") -> Future:
        derived = Future(self.loop, name)

        def forward(source: Future) -> None:
            if derived.state != PENDING:
                return  # The consumer already settled (cancelled) the derived future: nothing to deliver to.
            if source.state == CANCELLED:
                derived._settle(CANCELLED)
                return
            if source.state == REJECTED:
                source.observed = True  # The error is handed on to the derived future, which now owns it.
            handler = on_fulfilled if source.state == FULFILLED else on_rejected
            if handler is None:
                derived._settle(source.state, source.value, source.error)
                return
            try:
                value = handler(source.value if source.state == FULFILLED else source.error)
            except Exception as error:
                derived._settle(REJECTED, error=error)
            else:
                derived._settle(FULFILLED, value)

        self.add_done_callback(forward)
        return derived

    # Settlement, used by the Resolver and by then()
    def _settle(self, state: str, value: object = None, error: Exception | None = None) -> None:
        if self.state != PENDING:
            raise InvalidStateError(f"{self.name} is already {self.state}")
        self.loop.settling += 1
        self.state, self.value, self.error = state, value, error
        self.transitions.append((self.loop.now, state))
        callbacks, self.callbacks = self.callbacks, []
        for fn in callbacks:
            self._schedule(fn)
        self.loop.settling -= 1

    def _schedule(self, fn: Callable[[Future], None]) -> None:
        def run() -> None:
            assert self.loop.settling == 0, "a callback ran inside a settle call"
            assert self.state != PENDING, "a callback ran before its future settled"
            self.callback_runs.append(self.loop.now)
            fn(self)

        self.loop.call_soon(run)


class Resolver:
    """The producer's side: the only public way to fulfill or reject its future."""

    def __init__(self, loop: Loop, name: str) -> None:
        self.future = Future(loop, name)

    def fulfill(self, value: object) -> None:
        self.future._settle(FULFILLED, value)

    def reject(self, error: Exception) -> None:
        self.future._settle(REJECTED, error=error)


@dataclass
class Store:
    requests: int = 0
    replies: int = 0
    ignored: int = 0
    refused: int = 0


def lookup(loop: Loop, store: Store, order_id: int, duplicate_at: int | None = None) -> Future:
    """The producer: sends the request now, settles the future when the reply has been checked."""
    resolver = Resolver(loop, f"lookup {order_id}")
    store.requests += 1

    def reply_arrives() -> None:
        store.replies += 1
        if resolver.future.cancelled():
            store.ignored += 1
            return
        loop.call_at(loop.now + CHECK_MS, check_reply)

    def check_reply() -> None:
        if resolver.future.cancelled():
            store.ignored += 1
            return
        record = ORDERS_STORE.get(order_id)
        if record is None:
            resolver.reject(LookupFailed(f"order {order_id} not found"))
        else:
            resolver.fulfill(record)

    def buggy_second_reply() -> None:
        try:
            resolver.fulfill("1 item, packed")
        except InvalidStateError:
            store.refused += 1

    loop.call_at(loop.now + SEND_MS + STORE_WAIT_MS, reply_arrives)
    if duplicate_at is not None:
        loop.call_at(duplicate_at, buggy_second_reply)
    return resolver.future


def transitions_text(future: Future) -> str:
    text = " -> ".join(f"{state} {ms}" for ms, state in future.transitions)
    return text + (" (at end)" if future.state == PENDING else "")


def times_text(times: list[int]) -> str:
    return ", ".join(map(str, times)) if times else "none"


# ---------------------------------------------------------------- scenarios


@dataclass
class Scenario:
    name: str
    future: Future
    store_replies: str
    refused: int


def scenarios() -> list[Scenario]:
    rows: list[Scenario] = []

    loop, store = Loop(), Store()
    f42 = lookup(loop, store, 42)
    try:
        f42.result()
        pending_result_refused = False
    except InvalidStateError:
        pending_result_refused = True
    seen: list[object] = []
    f42.add_done_callback(lambda fut: seen.append(fut.result()))
    loop.call_at(LATE_CALLBACK_AT_MS, lambda: f42.add_done_callback(lambda fut: seen.append(fut.result())))
    loop.run()
    assert pending_result_refused, "result() on a pending future must raise"
    assert f42.transitions == [(0, PENDING), (LOOKUP_MS, FULFILLED)]
    assert f42.callback_runs == [LOOKUP_MS, LATE_CALLBACK_AT_MS], "each callback runs once, early or late"
    assert seen == [ORDERS_STORE[42]] * 2
    rows.append(Scenario("Lookup 42", f42, str(store.replies), store.refused))

    loop, store = Loop(), Store()
    f99 = lookup(loop, store, 99)
    errors: list[Exception | None] = []
    f99.add_done_callback(lambda fut: errors.append(fut.exception()))
    loop.run()
    assert f99.transitions == [(0, PENDING), (LOOKUP_MS, REJECTED)]
    assert [str(e) for e in errors] == ["order 99 not found"] and not loop.unobserved()
    rows.append(Scenario("Lookup 99", f99, str(store.replies), store.refused))

    loop, store = Loop(), Store()
    fc = lookup(loop, store, 42)
    cancel_results: list[bool] = []
    fc.add_done_callback(lambda fut: None)
    loop.call_at(CANCEL_AT_MS, lambda: cancel_results.append(fc.cancel()))
    loop.call_at(CANCEL_AT_MS + 1, lambda: cancel_results.append(fc.cancel()))
    loop.run()
    assert fc.transitions == [(0, PENDING), (CANCEL_AT_MS, CANCELLED)]
    assert cancel_results == [True, False], "cancel() works once, on a pending future"
    assert fc.callback_runs == [CANCEL_AT_MS]
    assert (store.replies, store.ignored) == (1, 1), "cancelling the handle must not stop the store's work"
    try:
        fc.result()
        raise AssertionError("result() on a cancelled future must raise")
    except Cancelled:
        pass
    rows.append(Scenario(f"Cancel at {CANCEL_AT_MS} ms", fc, f"{store.replies} ignored", store.refused))

    loop, store = Loop(), Store()
    orphan = Resolver(loop, "no producer").future  # the Resolver is dropped: nobody can settle this future
    orphan.add_done_callback(lambda fut: None)
    loop.run()
    assert orphan.state == PENDING and orphan.callback_runs == [], "a future with no producer stays pending"
    assert store.requests == store.replies == loop.events_run == 0, "creating a future starts no work"
    rows.append(Scenario("No producer", orphan, str(store.replies), store.refused))

    loop, store = Loop(), Store()
    fd = lookup(loop, store, 42, duplicate_at=DUPLICATE_AT_MS)
    fd.add_done_callback(lambda fut: None)
    loop.run()
    assert fd.transitions == [(0, PENDING), (LOOKUP_MS, FULFILLED)] and fd.value == ORDERS_STORE[42]
    assert store.refused == 1 and fd.callback_runs == [LOOKUP_MS], "a second settle is refused"
    rows.append(Scenario("Settle twice", fd, str(store.replies), store.refused))

    rows.append(stock_scenario())
    return rows


STOCK_RESULT: dict[str, list[int]] = {}


def stock_scenario() -> Scenario:
    loop = Loop()
    resolver = Resolver(loop, "stock level")
    one_future_seen: list[int] = []
    per_item_seen: list[int] = []
    refused = 0

    def push(units: int) -> None:
        nonlocal refused
        per_item_seen.append(units)  # a callback per update: the stream alternative
        try:
            resolver.fulfill(units)
        except InvalidStateError:
            refused += 1

    resolver.future.add_done_callback(lambda fut: one_future_seen.append(fut.result()))
    for at_ms, units in STOCK_UPDATES:
        loop.call_at(at_ms, partial(push, units))
    loop.run()
    first_ms, first_units = STOCK_UPDATES[0]
    assert resolver.future.transitions == [(0, PENDING), (first_ms, FULFILLED)]
    assert one_future_seen == [first_units] and refused == len(STOCK_UPDATES) - 1
    assert per_item_seen == [units for _, units in STOCK_UPDATES]
    STOCK_RESULT.update(one_future=one_future_seen, per_item=per_item_seen)
    return Scenario(f"{len(STOCK_UPDATES)} stock values", resolver.future, "-", refused)


# ---------------------------------------------------------------- polling vs registered


@dataclass
class Detection:
    checks: int
    wasted: int
    delays: list[int]
    callbacks: int


def consume(starts: tuple[tuple[int, int], ...], poll_ms: int | None) -> Detection:
    """poll_ms=None: register a callback. Otherwise check done() every poll_ms, from poll_ms on."""
    loop, store = Loop(), Store()
    futures: dict[int, Future] = {}
    noticed: dict[int, int] = {}
    callbacks = 0

    def notice(order_id: int, future: Future) -> None:
        nonlocal callbacks
        if poll_ms is None:
            callbacks += 1
        future.exception()  # read the outcome, so an error is observed
        noticed[order_id] = loop.now

    def start(order_id: int) -> None:
        future = futures[order_id] = lookup(loop, store, order_id)
        if poll_ms is None:
            future.add_done_callback(partial(notice, order_id))

    def poll() -> None:
        for order_id, future in futures.items():
            if order_id not in noticed and future.done():
                notice(order_id, future)
        if len(noticed) < len(starts):
            loop.call_at(loop.now + poll_ms, poll, POLL)

    for order_id, at_ms in starts:
        loop.call_at(at_ms, partial(start, order_id))
    if poll_ms is not None:
        loop.call_at(poll_ms, poll, POLL)
    loop.run()

    assert len(noticed) == len(starts) and not loop.unobserved()
    checks = sum(f.done_checks for f in futures.values())
    delays = []
    for order_id, at_ms in starts:
        settled_ms = futures[order_id].transitions[-1][0]
        assert settled_ms == at_ms + LOOKUP_MS
        delays.append(noticed[order_id] - settled_ms)
        if poll_ms is None:
            assert futures[order_id].done_checks == 0
        else:
            # Checks fall on multiples of poll_ms, from the first one at or after the start, to the first at or after settling.
            first = math.ceil(max(at_ms, poll_ms) / poll_ms)
            last = math.ceil(settled_ms / poll_ms)
            assert futures[order_id].done_checks == last - first + 1
            assert noticed[order_id] == last * poll_ms
    return Detection(checks, checks - len(starts) if poll_ms else 0, delays, callbacks)


# ---------------------------------------------------------------- chaining and error ownership


def chain(order_id: int, error_handler: bool = True) -> dict[str, Future | dict[str, int]]:
    loop, store = Loop(), Store()
    runs = {"format": 0, "to_not_found": 0, "show": 0, "show_error": 0}

    def format_line(record: str) -> str:
        runs["format"] += 1
        return f"order {order_id}: {record}"

    def to_not_found(error: Exception) -> str:
        runs["to_not_found"] += 1
        if isinstance(error, LookupFailed):
            raise NotFound(f"no order {order_id}") from error
        raise error

    def show(text: str) -> str:
        runs["show"] += 1
        return text

    def show_error(error: Exception) -> str:
        runs["show_error"] += 1
        return f"screen: {error}"

    looked = lookup(loop, store, order_id)
    text = looked.then(format_line, name="text")
    mapped = text.then(None, to_not_found, name="mapped")
    shown = mapped.then(show, show_error if error_handler else None, name="shown")
    loop.run()
    return {"lookup": looked, "text": text, "mapped": mapped, "shown": shown, "runs": runs, "loop": loop}


def cancelled_source_chain() -> Future:
    """Cancel the lookup itself: its derived future is cancelled too, and the handler never runs."""
    loop, store = Loop(), Store()
    runs: list[str] = []
    looked = lookup(loop, store, 42)
    text = looked.then(lambda record: runs.append(record), name="text")
    loop.call_at(CANCEL_AT_MS, looked.cancel)
    loop.run()
    assert text.transitions == [(0, PENDING), (CANCEL_AT_MS, CANCELLED)] and runs == []
    assert (store.replies, store.ignored) == (1, 1)
    return text


DERIVED_CANCEL_AT_MS = 1


def cancelled_derived_chain() -> dict[str, object]:
    """Cancel only the derived future while its source is pending: cancellation does not flow up the chain."""
    loop, store = Loop(), Store()
    runs: list[str] = []
    looked = lookup(loop, store, 99)
    text = looked.then(lambda record: runs.append("format"), lambda error: runs.append("on_error"), name="text")
    loop.call_at(DERIVED_CANCEL_AT_MS, text.cancel)
    loop.run()
    assert text.transitions == [(0, PENDING), (DERIVED_CANCEL_AT_MS, CANCELLED)]
    assert looked.transitions == [(0, PENDING), (LOOKUP_MS, REJECTED)], "the source still settles"
    assert runs == [], "no handler runs for a derived future that is already settled"
    assert loop.unobserved() == [looked], "a settled derived future does not take the source's error"
    assert (store.requests, store.replies, store.ignored) == (1, 1, 0)
    return {"looked": looked, "text": text, "unobserved": [f.name for f in loop.unobserved()]}


def queue_order() -> list[tuple[str, int]]:
    """Two subscribers and a 1 ms poller on one lookup: a poll already due runs in the settling turn, the
    subscribers in the next turn, in subscription order, and neither waits in the timer queue."""
    loop, store = Loop(), Store()
    log: list[tuple[str, int]] = []
    looked = lookup(loop, store, 42)
    looked.add_done_callback(lambda f: log.append(("A", loop.now)))
    looked.add_done_callback(lambda f: log.append(("B", loop.now)))

    def poll() -> None:
        if looked.done():
            log.append(("poll", loop.now))
        else:
            loop.call_at(loop.now + 1, poll, POLL)

    loop.call_at(1, poll, POLL)
    loop.run()
    assert log == [("poll", LOOKUP_MS), ("A", LOOKUP_MS), ("B", LOOKUP_MS)], log
    timers = 2 + LOOKUP_MS  # reply_arrives, check_reply, and one poll per ms from 1 to the settle ms
    assert (loop.timers_run, loop.ready_runs) == (timers, 2), "callbacks go to the ready queue, not the timer queue"
    return log


def ownership_rows() -> list[tuple[str, int, list[str]]]:
    rows: list[tuple[str, Loop]] = []

    loop, store = Loop(), Store()
    lookup(loop, store, 99)
    loop.run()
    rows.append(("Nobody reads it", loop))

    loop, store = Loop(), Store()
    f = lookup(loop, store, 99)
    f.then(lambda record: record, name="text")
    loop.run()
    rows.append(("then(format), nothing after", loop))

    loop, store = Loop(), Store()
    f = lookup(loop, store, 99)
    f.add_done_callback(lambda fut: fut.exception())
    loop.run()
    rows.append(("Callback reads exception()", loop))

    full = chain(99)
    rows.append(("Chain ending in show_error", full["loop"]))

    result = []
    for label, run_loop in rows:
        rejected = sum(fut.state == REJECTED for fut in run_loop.futures)
        result.append((label, rejected, [fut.name for fut in run_loop.unobserved()]))
    assert [names for _, _, names in result] == [["lookup 99"], ["text"], [], []]
    return result


# ---------------------------------------------------------------- the same rules in real Python


RULES = (
    "Settle a second time",
    "result() while pending",
    "Callback added before settling",
    "Callback added after settling",
    "cancel() while pending",
    "Rejected, never read, then freed",
)


def model_rules() -> dict[str, str]:
    loop = Loop()
    resolver = Resolver(loop, "model")
    f = resolver.future
    order: list[str] = ["model"]
    cells: dict[str, str] = {}
    try:
        f.result()
    except InvalidStateError as error:
        cells[RULES[1]] = f"raises\n{type(error).__name__}"
    f.add_done_callback(lambda _: order.append("before"))
    resolver.fulfill("2 items, packed")
    order.append("settle returned")
    f.add_done_callback(lambda _: order.append("after"))
    order.append("add returned")
    try:
        resolver.fulfill("again")
    except InvalidStateError as error:
        cells[RULES[0]] = f"refused:\n{type(error).__name__}"
    loop.run()
    assert order == ["model", "settle returned", "add returned", "before", "after"]
    cells[RULES[2]] = "runs later,\nfrom the queue"
    cells[RULES[3]] = "runs later,\nfrom the queue"
    g = Resolver(loop, "model cancel").future
    g.add_done_callback(lambda _: order.append("cancel callback"))
    if g.cancel():
        loop.run()
    assert g.cancelled() and order[-1] == "cancel callback"
    cells[RULES[4]] = "CANCELLED;\ncallbacks run"
    h = Resolver(loop, "model unread")
    h.reject(LookupFailed("order 99 not found"))
    assert [fut.name for fut in loop.unobserved()] == ["model unread"]
    cells[RULES[5]] = "counted at\nthe end"
    return cells


def asyncio_rules() -> tuple[dict[str, str], list[str]]:
    cells: dict[str, str] = {}
    reports: list[str] = []

    async def main() -> None:
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(lambda _loop, context: reports.append(context["message"]))
        order: list[str] = []
        f = loop.create_future()
        try:
            f.result()
        except asyncio.InvalidStateError as error:
            cells[RULES[1]] = f"raises\n{type(error).__name__}"
        f.add_done_callback(lambda _: order.append("before"))
        f.set_result("2 items, packed")
        order.append("set_result returned")
        f.add_done_callback(lambda _: order.append("after"))
        order.append("add returned")
        try:
            f.set_result("again")
        except asyncio.InvalidStateError as error:
            cells[RULES[0]] = f"refused:\n{type(error).__name__}"
        await asyncio.sleep(0)
        assert order == ["set_result returned", "add returned", "before", "after"], order
        cells[RULES[2]] = "runs later,\nfrom the loop"
        cells[RULES[3]] = "runs later,\nfrom the loop"
        g = loop.create_future()
        g.add_done_callback(lambda _: order.append("cancel callback"))
        assert g.cancel()
        await asyncio.sleep(0)
        assert g.cancelled() and order[-1] == "cancel callback"
        cells[RULES[4]] = "CANCELLED;\ncallbacks run"
        unread = loop.create_future()
        unread.set_exception(LookupFailed("order 99 not found"))
        read = loop.create_future()
        read.set_exception(LookupFailed("order 99 not found"))
        read.exception()
        del unread, read
        gc.collect()
        assert reports == ["Future exception was never retrieved"], reports
        cells[RULES[5]] = "reported to\nthe loop"

    asyncio.run(main())
    return cells, reports


class _Records(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def cf_rules() -> dict[str, str]:
    cells: dict[str, str] = {}
    order: list[str] = []
    f: concurrent.futures.Future = concurrent.futures.Future()
    try:
        f.result(timeout=0)
    except TimeoutError as error:
        cells[RULES[1]] = f"waits; with\ntimeout=0:\n{type(error).__name__}"
    f.add_done_callback(lambda _: order.append("before"))
    f.set_result("2 items, packed")
    order.append("set_result returned")
    f.add_done_callback(lambda _: order.append("after"))
    order.append("add returned")
    try:
        f.set_result("again")
    except concurrent.futures.InvalidStateError as error:
        cells[RULES[0]] = f"refused:\n{type(error).__name__}"
    assert order == ["before", "set_result returned", "after", "add returned"], order
    cells[RULES[2]] = "runs inside\nset_result"
    cells[RULES[3]] = "runs inside\nadd_done_callback"
    g: concurrent.futures.Future = concurrent.futures.Future()
    g.add_done_callback(lambda _: order.append("cancel callback"))
    assert g.cancel() and g.cancelled() and order[-1] == "cancel callback"
    cells[RULES[4]] = "CANCELLED;\ncallbacks run"
    records = _Records()
    root = logging.getLogger()
    root.addHandler(records)
    try:
        unread: concurrent.futures.Future = concurrent.futures.Future()
        unread.set_exception(LookupFailed("order 99 not found"))
        del unread
        gc.collect()
    finally:
        root.removeHandler(records)
    assert records.records == []
    cells[RULES[4 + 1]] = "nothing\nreported"
    return cells


# ---------------------------------------------------------------- output


def main() -> None:
    console = Console()
    console.print("[bold]A minimal Future: one completion, one producer, many readers[/bold]")
    console.print(
        f"Lookup (standard step A): send {SEND_MS} ms, store wait {STORE_WAIT_MS} ms, check {CHECK_MS} ms, so a "
        f"lookup started at 0 ms settles at {LOOKUP_MS} ms. Order 99 is missing: its future is rejected with "
        "\"order 99 not found\". Consumer callbacks, handlers, and checks take no virtual time."
    )
    console.print(
        "Loop rules (AP 1.6): due timers join the back of the ready queue; a callback queued during a turn "
        "runs in the next turn. Timers due at the same ms: producer steps before polls, else in the order added."
    )
    console.print(
        f"[bold]Predict first:[/bold] one consumer checks done() every {BATCH_POLL_MS} ms, another registers a "
        f"callback. For lookup 42, how many checks does each make, and how late does each notice? If the "
        f"consumer cancels the future at {CANCEL_AT_MS} ms, does the store still do the lookup? What does a "
        "future with no producer end as?\n"
    )

    rows = scenarios()
    table = Table(title="Future transitions (virtual ms)")
    for header, width in (("Scenario", 14), ("Transitions", 24), ("Callbacks ran at", 9),
                          ("Store replies", 9), ("Refused settles", 7)):
        table.add_column(header, width=width, justify="left" if width > 9 else "right")
    for row in rows:
        table.add_row(row.name, transitions_text(row.future), times_text(row.future.callback_runs),
                      row.store_replies, str(row.refused))
    console.print(table)
    console.print(
        f"Lookup 42: one callback added at 0 ms and one at {LATE_CALLBACK_AT_MS} ms, after settling; each ran "
        f"once. The cancelled lookup's store reply still came at {SEND_MS + STORE_WAIT_MS} ms and was ignored. "
        f"Stock: one future delivered {len(STOCK_RESULT['one_future'])} of {len(STOCK_UPDATES)} values; "
        f"a callback per update delivered {len(STOCK_RESULT['per_item'])}."
    )

    single = {p: consume(((42, 0),), p) for p in POLL_PERIODS_MS}
    single_registered = consume(((42, 0),), None)
    batch = consume(BATCH_STARTS, BATCH_POLL_MS)
    batch_registered = consume(BATCH_STARTS, None)
    for p, d in single.items():
        assert d.checks == math.ceil(LOOKUP_MS / p) and d.wasted == d.checks - 1
        assert d.delays == [p * math.ceil(LOOKUP_MS / p) - LOOKUP_MS]
    for registered in (single_registered, batch_registered):
        assert registered.checks == registered.wasted == sum(registered.delays) == 0
    assert single_registered.callbacks == 1 and batch_registered.callbacks == len(BATCH_STARTS)
    assert single[1].checks > single[2].checks > single[4].checks and single[1].delays < single[4].delays

    table = Table(title="Polling vs registered completion (virtual ms)")
    for header, width, justify in (("Consumer", 19, "left"), ("Orders", 10, "left"), ("done() checks", 7, "right"),
                                   ("Wasted checks", 7, "right"), ("Noticed late by", 8, "right"),
                                   ("Callbacks run", 9, "right")):
        table.add_column(header, width=width, justify=justify)
    for p, d in single.items():
        table.add_row(f"Poll every {p} ms", "42", str(d.checks), str(d.wasted), times_text(d.delays), "0")
    table.add_row("Registered callback", "42", "0", "0", times_text(single_registered.delays),
                  str(single_registered.callbacks), end_section=True)
    orders = ", ".join(str(order) for order, _ in BATCH_STARTS)
    table.add_row(f"Poll every {BATCH_POLL_MS} ms", orders, str(batch.checks), str(batch.wasted),
                  times_text(batch.delays), "0")
    table.add_row("Registered callback", orders, "0", "0", times_text(batch_registered.delays),
                  str(batch_registered.callbacks))
    console.print(table)
    starts = ", ".join(str(at) for _, at in BATCH_STARTS)
    console.print(
        f"Batch: {orders} start at {starts} ms and settle {LOOKUP_MS} ms later. A wasted check found the "
        "future still pending. Late by = ms from settling to the consumer noticing."
    )

    chains = {order: chain(order) for order in (42, 99)}
    r42, r99 = chains[42]["runs"], chains[99]["runs"]
    assert r42 == {"format": 1, "to_not_found": 0, "show": 1, "show_error": 0}
    assert r99 == {"format": 0, "to_not_found": 1, "show": 0, "show_error": 1}
    for order, c in chains.items():
        assert [c[n].state for n in ("lookup", "text", "mapped")] == (
            [FULFILLED] * 3 if order == 42 else [REJECTED] * 3)
        assert c["shown"].state == FULFILLED and not c["loop"].unobserved()
        assert all(c[n].transitions[-1][0] == LOOKUP_MS for n in ("lookup", "text", "mapped", "shown"))
        assert c["loop"].settling == 0
    assert isinstance(chains[99]["mapped"].error, NotFound)
    assert isinstance(chains[99]["mapped"].error.__cause__, LookupFailed)
    assert chains[99]["text"].error is chains[99]["lookup"].error, "a skipped stage passes the same error on"
    assert chains[99]["shown"].value == "screen: no order 99"

    def cell(c: dict, name: str, ran: str, skipped: str) -> str:
        f = c[name]
        outcome = f"'{f.value}'" if f.state == FULFILLED else f"{type(f.error).__name__}: {f.error}"
        return f"{f.state} at {f.transitions[-1][0]}\n{ran if ran else skipped}\n{outcome}"

    def note(c: dict, handler: str) -> str:
        return f"{handler} ran" if c["runs"][handler] else f"{handler} skipped"

    console.print(
        "\nChain: text = lookup.then(format); mapped = text.then(None, to_not_found); shown = "
        "mapped.then(show, show_error). to_not_found turns LookupFailed into NotFound."
    )
    table = Table(title="One chain, two orders: each future's final state")
    table.add_column("Future", width=6)
    table.add_column("Order 42", width=29)
    table.add_column("Order 99", width=33)
    table.add_row("lookup", cell(chains[42], "lookup", "settled by the store", ""),
                  cell(chains[99], "lookup", "settled by the store", ""))
    for name, handler in (("text", "format"), ("mapped", "to_not_found")):
        table.add_row(name, cell(chains[42], name, note(chains[42], handler), ""),
                      cell(chains[99], name, note(chains[99], handler), ""))
    table.add_row("shown", cell(chains[42], "shown", note(chains[42], "show"), ""),
                  cell(chains[99], "shown", note(chains[99], "show_error"), ""))
    console.print(table)
    cancelled_text = cancelled_source_chain()
    console.print(
        f"Cancel the lookup itself at {CANCEL_AT_MS} ms instead: text became {cancelled_text.state} at "
        f"{cancelled_text.transitions[-1][0]} ms, and format never ran."
    )
    derived = cancelled_derived_chain()
    console.print(
        f"Cancel only text (order 99) at {DERIVED_CANCEL_AT_MS} ms: the lookup still became "
        f"{derived['looked'].state} at {derived['looked'].transitions[-1][0]} ms, no handler ran, and "
        f"unobserved at the end: {', '.join(derived['unobserved'])}."
    )
    order = queue_order()
    console.print(
        f"Two subscribers (A, B) and a 1 ms poller on lookup 42, all at {order[0][1]} ms: "
        f"{', '.join(name for name, _ in order)}. The poll was already due, so it ran in the settling turn; "
        "A and B ran in the next turn, in subscription order."
    )

    owners = ownership_rows()
    table = Table(title="Who owns order 99's error? (counted when the run ends)")
    for header, width, justify in (("How order 99's future is used", 28, "left"), ("Rejected futures", 8, "right"),
                                   ("Unobserved", 10, "right"), ("Which", 10, "left")):
        table.add_column(header, width=width, justify=justify)
    for label, rejected, names in owners:
        table.add_row(label, str(rejected), str(len(names)), ", ".join(names) or "-")
    console.print(table)

    model = model_rules()
    real_asyncio, reports = asyncio_rules()
    real_cf = cf_rules()
    assert set(model) == set(real_asyncio) == set(real_cf) == set(RULES)
    assert model[RULES[0]] == real_asyncio[RULES[0]] == real_cf[RULES[0]]
    host = f"{platform.system()}, CPython {platform.python_version()}"
    table = Table(title=f"The same rules in real Python ({host})")
    for header, width in (("Rule", 14), ("This model", 17), ("asyncio.Future", 17), ("cf.Future", 17)):
        table.add_column(header, width=width)
    for rule in RULES:
        table.add_row(rule, model[rule], real_asyncio[rule], real_cf[rule], end_section=True)
    console.print(table)
    console.print(f"cf = concurrent.futures. asyncio's exception handler received: \"{reports[0]}\".")

    console.print(
        "\n[bold]Deterministic model.[/bold] The clock, the store, the producer, and every consumer are "
        "simulated; costs are the standard lookup's invented inputs. Not measured: real elapsed time, the cost "
        "of a check or a callback, a real store, threads, or memory."
    )
    console.print(
        f"[bold]Local observation ({host}).[/bold] The last table ran real asyncio.Future and "
        "concurrent.futures.Future objects with no threads and no sleeps, and asserts only the order of calls "
        "and what was reported. Not measured: any timing."
    )

    poll2 = single[BATCH_POLL_MS]
    unobserved = sum(1 for _, _, names in owners if names)
    console.print("\n[bold yellow]Key Architect Insight[/bold yellow]")
    console.print(
        f"Polling every {BATCH_POLL_MS} ms made {poll2.checks} checks for one lookup ({poll2.wasted} wasted) and "
        f"noticed {poll2.delays[0]} ms late; a registered callback made 0 checks and ran at the settle ms."
    )
    console.print(
        f"A future is a handle, not the work: cancelling it at {CANCEL_AT_MS} ms left the store's reply "
        "arriving anyway, and a future with no producer was still PENDING when the run ended."
    )
    console.print(
        f"Errors need an owner: {unobserved} of {len(owners)} ways of using order 99's future ended with a "
        "rejected future that nobody read."
    )


if __name__ == "__main__":
    main()
