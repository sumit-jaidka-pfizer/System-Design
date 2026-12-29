r"""Nested vs named vs future-like callbacks for one order summary.

The standard order summary (A lookup, then B stock check and C shipping quote
overlapped, then D build) is written three ways on top of one callback API:
(1) nested callbacks defined inline, (2) named continuations with a small saved
state record, and (3) a tiny promise-like `then` abstraction (a preview of
AP 1.2). One virtual clock and event queue drive orders 42, 43, 44, 45, and 99
through each, and a scripted service replays B's and C's replies in both
arrival orders, each ok, an error, or an error followed by a late success. The
lab asserts identical traces and one outcome per order, counts callbacks and
error paths, and reads the shape of each implementation's code with `ast`.

It then breaks the callback contract on purpose: sources that call back twice,
call both success and error, never call back, or sometimes call back inside the
call; continuation chains that grow the call stack; and errors raised inside a
callback. The last part observes real `asyncio` and `concurrent.futures`
callback ordering on this machine.

Deterministic model, plus a local observation of real Python (ordering and
Python's recursion limit only; no timing).

Run from the workspace root on Windows:
    .\.venv\Scripts\python.exe .\Async-Programming\01-Execution-Techniques\labs\callback_orders.py
"""

import ast
import asyncio
import concurrent.futures
import heapq
import inspect
import sys
import textwrap
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial

from rich.console import Console
from rich.table import Table
from rich.text import Text

SEND_MS = 1
CHECK_MS = 1
BUILD_MS = 1
WAIT_MS = {"A": 3, "B": 2, "C": 4}
STEP_ROWS = {"A": "A lookup", "B": "B stock", "C": "C quote", "D": "D build"}
ORDERS_STORE = {42: "2 items, packed", 43: "3 items, packed", 44: "1 item, packed", 45: "4 items, packed"}
OUT_OF_STOCK = {43, 44}
STOCK_TIMES_OUT = {45}
QUOTES = {42: "7.50", 43: "9.00", 45: "6.00"}
SUMMARY_ORDERS = (42, 43, 44, 45, 99)
DUPLICATE_AFTER_MS = 2
CHAIN_SHORT = 100
CHAIN_LONG = 10_000
MAX_EVENTS = 200

type Callback = Callable[..., None]


@dataclass(order=True)
class TimerEvent:
    due: int
    seq: int
    label: str = field(compare=False)
    action: Callable[[], None] = field(compare=False)


@dataclass
class Loop:
    """One worker, a virtual clock, a ready line of callbacks (FIFO), and timer events ordered by due time.

    call_soon puts a callback at the back of the ready line: it runs after the code running now and after the
    callbacks already waiting, and before any timer that falls due later (AP 1.6's turn rules).
    """

    max_events: int = MAX_EVENTS
    now: int = 0
    seq: int = 0
    events_run: int = 0
    late_ms: int = 0
    soon: deque[tuple[str, Callable[[], None]]] = field(default_factory=deque)
    timers: list[TimerEvent] = field(default_factory=list)
    marks: dict[str, dict[int, str]] = field(default_factory=dict)
    uncaught: list[str] = field(default_factory=list)
    then_handlers: int = 0

    def call_soon(self, action: Callable[[], None], label: str = "soon") -> None:
        self.soon.append((label, action))

    def call_at(self, due: int, action: Callable[[], None], label: str) -> None:
        assert due >= self.now, "a timer event cannot be due in the past"
        heapq.heappush(self.timers, TimerEvent(due, self.seq, label, action))
        self.seq += 1

    def mark(self, row: str, start: int, end: int, mark: str) -> None:
        for ms in range(start, end):
            assert ms not in self.marks.setdefault(row, {}), f"{row} has two marks at {ms} ms"
            self.marks[row][ms] = mark

    def run_step(self, row: str, ms: int) -> None:
        """The worker runs `ms` of work for `row`: the clock moves on, and nothing else runs meanwhile."""
        self.mark(row, self.now, self.now + ms, "1")
        self.now += ms

    def run(self) -> None:
        """One turn at a time, following AP 1.6's turn rules (no I/O and no cancellation here).

        If nothing is ready, the clock jumps to the next timer's due time. Timers that are due move to the back
        of the ready line. Then exactly the callbacks in the line at that moment run, front first; a callback
        scheduled during the turn waits for the next turn.
        """
        while self.soon or self.timers:
            if not self.soon:
                self.now = max(self.now, self.timers[0].due)
            while self.timers and self.timers[0].due <= self.now:
                event = heapq.heappop(self.timers)
                self.soon.append((event.label, partial(self._run_timer, event)))
            for _ in range(len(self.soon)):
                self.events_run += 1
                assert self.events_run <= self.max_events, "the loop did not settle"
                label, action = self.soon.popleft()
                try:
                    action()
                except AssertionError:
                    raise
                except Exception as exc:  # what a real event loop does: report it, keep going
                    self.uncaught.append(f"Exception in callback {label}: {exc!r}")

    def _run_timer(self, event: TimerEvent) -> None:
        self.late_ms += self.now - event.due
        event.action()


@dataclass
class Counts:
    registered: int = 0
    invoked: int = 0
    error_invoked: int = 0


@dataclass
class Services:
    """The callback API: each call sends a request now and invokes exactly one of its two callbacks later."""

    loop: Loop
    counts: Counts = field(default_factory=Counts)
    waits: dict[str, int] = field(default_factory=lambda: dict(WAIT_MS))

    def _call(self, step: str, ok: bool, value: str, on_success: Callback, on_error: Callback,
              late_success: str = "") -> None:
        self.counts.registered += 2
        self.loop.run_step(step, SEND_MS)
        due = self.loop.now + self.waits[step]
        self.loop.mark(step, self.loop.now, due, ".")

        def deliver(ok: bool, value: str) -> None:
            self.counts.invoked += 1
            if ok:
                on_success(value)
            else:
                self.counts.error_invoked += 1
                on_error(value)

        self.loop.call_at(due, partial(deliver, ok, value), step)
        if late_success:  # a faulty source: it reported a timeout, then its real reply arrives anyway
            self.loop.call_at(due + DUPLICATE_AFTER_MS, partial(deliver, True, late_success), step)

    def get(self, order_id: int, on_success: Callback, on_error: Callback) -> None:
        record = ORDERS_STORE.get(order_id)
        self._call("A", record is not None, record or f"order {order_id} not found", on_success, on_error)

    def check(self, order_id: int, on_success: Callback, on_error: Callback) -> None:
        if order_id in STOCK_TIMES_OUT:
            self._call("B", False, f"stock check for {order_id} timed out", on_success, on_error, "in stock")
            return
        in_stock = order_id not in OUT_OF_STOCK
        self._call("B", in_stock, "in stock" if in_stock else f"order {order_id} out of stock", on_success, on_error)

    def quote(self, order_id: int, on_success: Callback, on_error: Callback) -> None:
        quote = QUOTES.get(order_id)
        self._call("C", quote is not None, quote or f"no shipping route for {order_id}", on_success, on_error)


@dataclass
class ScriptedServices(Services):
    """The same API, but B's and C's replies follow a script: ok, an error, or an error then a late success."""

    script: dict[str, str] = field(default_factory=dict)
    arrived: list[str] = field(default_factory=list)

    def check(self, order_id: int, on_success: Callback, on_error: Callback) -> None:
        self._scripted("B", on_success, on_error)

    def quote(self, order_id: int, on_success: Callback, on_error: Callback) -> None:
        self._scripted("C", on_success, on_error)

    def _scripted(self, step: str, on_success: Callback, on_error: Callback) -> None:
        def seen(fn: Callback) -> Callback:
            def record_arrival(value: str) -> None:
                self.arrived.append(step)
                fn(value)
            return record_arrival

        kind = self.script[step]
        late = f"{step} ok" if kind == "error, then late ok" else ""
        self._call(step, kind == "ok", f"{step} ok" if kind == "ok" else f"{step} failed",
                   seen(on_success), seen(on_error), late)


def summary_text(order_id: int, record: str, stock: str, quote: str) -> str:
    return f"order {order_id}: {record}; {stock}; shipping {quote}"


# ---------------------------------------------------------------------------
# (1) Nested callbacks: every next step is defined inline, inside the previous one.
def summary_nested(svc: Services, order_id: int, on_done: Callback, on_fail: Callback) -> None:
    def on_record(record):
        svc.loop.run_step("A", CHECK_MS)
        parts = {}
        failed = False

        def on_quote(quote):
            svc.loop.run_step("C", CHECK_MS)
            if failed:
                return
            parts["quote"] = quote
            if len(parts) == 2:
                svc.loop.run_step("D", BUILD_MS)
                on_done(summary_text(order_id, record, parts["stock"], parts["quote"]))

        def on_quote_error(error):
            nonlocal failed
            svc.loop.run_step("C", CHECK_MS)
            if failed:
                return
            failed = True
            on_fail(error)

        def on_stock(stock):
            svc.loop.run_step("B", CHECK_MS)
            if failed:
                return
            parts["stock"] = stock
            if len(parts) == 2:
                svc.loop.run_step("D", BUILD_MS)
                on_done(summary_text(order_id, record, parts["stock"], parts["quote"]))

        def on_stock_error(error):
            nonlocal failed
            svc.loop.run_step("B", CHECK_MS)
            if failed:
                return
            failed = True
            on_fail(error)

        svc.quote(order_id, on_quote, on_quote_error)
        svc.check(order_id, on_stock, on_stock_error)

    def on_lookup_error(error):
        svc.loop.run_step("A", CHECK_MS)
        on_fail(error)

    svc.get(order_id, on_record, on_lookup_error)


# ---------------------------------------------------------------------------
# (2) Named continuations: flat functions; a small record holds what they share.
@dataclass
class SummaryState:
    svc: Services
    order_id: int
    on_done: Callback
    on_fail: Callback
    record: str = ""
    parts: dict[str, str] = field(default_factory=dict)
    failed: bool = False


def summary_named(svc: Services, order_id: int, on_done: Callback, on_fail: Callback, quote_first=True) -> None:
    state = SummaryState(svc, order_id, on_done, on_fail)
    svc.get(order_id, partial(on_record, state, quote_first), partial(on_step_error, state, "A"))


def on_record(state: SummaryState, quote_first: bool, record: str) -> None:
    state.svc.loop.run_step("A", CHECK_MS)
    state.record = record
    requests = [(state.svc.quote, "C"), (state.svc.check, "B")]
    for call, step in requests if quote_first else reversed(requests):
        call(state.order_id, partial(on_part, state, step), partial(on_step_error, state, step))


def on_part(state: SummaryState, step: str, value: str) -> None:
    state.svc.loop.run_step(step, CHECK_MS)
    if state.failed:
        return
    state.parts[step] = value
    if len(state.parts) == 2:
        state.svc.loop.run_step("D", BUILD_MS)
        state.on_done(summary_text(state.order_id, state.record, state.parts["B"], state.parts["C"]))


def on_step_error(state: SummaryState, step: str, error: str) -> None:
    state.svc.loop.run_step(step, CHECK_MS)
    if state.failed:
        return
    state.failed = True
    state.on_fail(error)


# ---------------------------------------------------------------------------
# (3) A tiny promise-like abstraction (AP 1.2 builds a real future). Written once, reused by every caller.
class Promise:
    def __init__(self, loop: Loop) -> None:
        self.loop, self.state, self.value = loop, "pending", None
        self.handlers: list[Callable[[], None]] = []

    @classmethod
    def resolved(cls, loop: Loop, value: object) -> Promise:
        promise = cls(loop)
        promise.resolve(value)
        return promise

    def resolve(self, value: object) -> None:
        self._settle("fulfilled", value)

    def reject(self, error: object) -> None:
        self._settle("rejected", error)

    def _settle(self, state: str, value: object) -> None:
        if self.state != "pending":
            return  # settles once: later calls are ignored
        self.state, self.value = state, value
        for handler in self.handlers:
            self.loop.call_soon(handler, "then")  # handlers always run later, never inside resolve
        self.handlers.clear()

    def then(self, on_ok: Callback, on_err: Callback | None = None) -> Promise:
        following = Promise(self.loop)
        self.loop.then_handlers += 1

        def run() -> None:
            fn = on_ok if self.state == "fulfilled" else on_err
            if fn is None:
                following._settle(self.state, self.value)  # pass the outcome down the chain
                return
            try:
                out = fn(self.value)
            except AssertionError:
                raise
            except Exception as exc:
                following.reject(exc)
                return
            if isinstance(out, Promise):
                out.then(following.resolve, following.reject)
            else:
                following.resolve(out)

        if self.state == "pending":
            self.handlers.append(run)
        else:
            self.loop.call_soon(run, "then")
        return following


def all_of(loop: Loop, items: list[Promise]) -> Promise:
    """Fulfil with every value, in input order, or reject with the first error (the hand-written join, once)."""
    joined, values, left = Promise(loop), [None] * len(items), [len(items)]

    def one_done(index: int, value: object) -> None:
        values[index] = value
        left[0] -= 1
        if left[0] == 0:
            joined.resolve(values)

    for index, item in enumerate(items):
        item.then(partial(one_done, index), joined.reject)
    return joined


def from_callbacks(svc: Services, step: str, call: Callable[..., None], order_id: int) -> Promise:
    """Adapt one callback-API call: check the reply (1 ms), then settle the promise."""
    promise = Promise(svc.loop)

    def checked(settle: Callback, value: str) -> None:
        svc.loop.run_step(step, CHECK_MS)
        settle(value)

    call(order_id, partial(checked, promise.resolve), partial(checked, promise.reject))
    return promise


def summary_promise(svc: Services, order_id: int, on_done: Callback, on_fail: Callback) -> None:
    lookup = from_callbacks(svc, "A", svc.get, order_id)
    parts = lookup.then(partial(request_parts, svc, order_id))
    parts.then(partial(build_from_parts, svc, order_id)).then(on_done, on_fail)


def request_parts(svc: Services, order_id: int, record: str) -> Promise:
    quote = from_callbacks(svc, "C", svc.quote, order_id)
    stock = from_callbacks(svc, "B", svc.check, order_id)
    return all_of(svc.loop, [Promise.resolved(svc.loop, record), stock, quote])


def build_from_parts(svc: Services, order_id: int, parts: list[str]) -> str:
    record, stock, quote = parts
    svc.loop.run_step("D", BUILD_MS)
    return summary_text(order_id, record, stock, quote)


IMPLEMENTATIONS = {
    "Nested": (summary_nested, [summary_nested]),
    "Named": (summary_named, [summary_named, SummaryState, on_record, on_part, on_step_error]),
    "Promise": (summary_promise, [summary_promise, request_parts, build_from_parts]),
}


def promise_contract_holds() -> bool:
    """The two rules the Promise version relies on: it settles once, and handlers run after resolve() returns."""
    loop, order = Loop(), []
    promise = Promise(loop)
    promise.then(lambda value: order.append(f"handler {value}"))
    promise.resolve(42)
    order.append("after resolve")
    promise.reject("late error")
    promise.resolve(43)
    loop.run()
    return promise.state == "fulfilled" and promise.value == 42 and order == ["after resolve", "handler 42"]


REPLY_KINDS = ("ok", "error", "error, then late ok")
ARRIVAL_ORDERS = {"BC": dict(WAIT_MS), "CB": {"A": 3, "B": 6, "C": 1}}  # B's reply first, or C's reply first


def check_every_arrival_order() -> int:
    """Each version must report exactly one outcome whatever order B's and C's replies arrive in: the first
    error to arrive, or the result. Order 42's lookup succeeds; B and C follow every pair of REPLY_KINDS."""
    runs = 0
    for arrival, waits in ARRIVAL_ORDERS.items():
        for b_kind in REPLY_KINDS:
            for c_kind in REPLY_KINDS:
                script = {"B": b_kind, "C": c_kind}
                errors = [step for step in arrival if script[step] != "ok"]
                expected = [("error", f"{errors[0]} failed")] if errors else [
                    ("result", summary_text(42, ORDERS_STORE[42], "B ok", "C ok"))]
                for impl, _ in IMPLEMENTATIONS.values():
                    loop = Loop()
                    svc = ScriptedServices(loop, waits=waits, script=script)
                    outcomes: list[tuple[str, str]] = []
                    impl(svc, 42, lambda summary: outcomes.append(("result", summary)),
                         lambda error: outcomes.append(("error", str(error))))
                    loop.run()
                    assert "".join(dict.fromkeys(svc.arrived)) == arrival, (arrival, svc.arrived)
                    assert outcomes == expected, (impl.__name__, arrival, script, outcomes)
                    runs += 1
    return runs


@dataclass
class SummaryRun:
    loop: Loop
    counts: Counts
    outcomes: list[tuple[int, str, str]]

    @property
    def trace(self) -> dict[str, str]:
        rows = {}
        for row in STEP_ROWS:
            marks = self.loop.marks.get(row, {})
            rows[row] = "".join(marks.get(ms, " ") for ms in range(max(marks, default=-1) + 1))
        return rows


def run_summary(impl: Callable[..., None], order_id: int, **options: object) -> SummaryRun:
    loop = Loop()
    svc = Services(loop)
    outcomes: list[tuple[int, str, str]] = []
    impl(
        svc, order_id,
        lambda summary: outcomes.append((loop.now, "result", summary)),
        lambda error: outcomes.append((loop.now, "error", str(error))),
        **options,
    )
    loop.run()
    return SummaryRun(loop, svc.counts, outcomes)


def code_shape(functions: list[Callable[..., object]]) -> tuple[int, int, int]:
    """Non-blank, non-comment lines; nesting (how many functions deep the deepest function is defined: a top-level
    function is 0); and error-handling spots (error handlers + already-failed checks). Same rule for every column."""
    lines = depth = spots = 0
    for fn in functions:
        source = textwrap.dedent(inspect.getsource(fn))
        lines += sum(1 for line in source.splitlines() if line.strip() and not line.strip().startswith("#"))
        tree = ast.parse(source)

        def deepest(node: ast.AST, level: int) -> int:
            best = level
            for child in ast.iter_child_nodes(node):
                nested = isinstance(child, (ast.FunctionDef, ast.Lambda))
                best = max(best, deepest(child, level + 1 if nested else level))
            return best

        depth = max(depth, deepest(tree, -1))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and "error" in node.name:
                spots += 1
            if isinstance(node, ast.If) and "failed" in ast.unparse(node.test):
                spots += 1
    return lines, depth, spots


# ---------------------------------------------------------------------------
# Part 2: once-only completion contract, on step A alone, with a receipt line as the side effect.
@dataclass
class Once:
    """Let the first completion through; ignore and report every later one. Records completion before calling."""

    settled: str = ""
    ignored: list[str] = field(default_factory=list)

    def wrap(self, kind: str, fn: Callback) -> Callback:
        def guarded(value: str) -> None:
            if self.settled:
                self.ignored.append(f"{kind} after {self.settled}")
                return
            self.settled = kind
            fn(value)

        return guarded


@dataclass
class FaultyStore:
    loop: Loop
    behaviour: str
    success_calls: int = 0
    error_calls: int = 0

    def get(self, order_id: int, on_success: Callback, on_error: Callback) -> None:
        self.loop.run_step("A", SEND_MS)
        due = self.loop.now + WAIT_MS["A"]

        def success() -> None:
            self.success_calls += 1
            on_success(ORDERS_STORE[order_id])

        def error() -> None:
            self.error_calls += 1
            on_error(f"order {order_id} lookup timed out")

        match self.behaviour:
            case "Correct":
                self.loop.call_at(due, success, "A")
            case "Calls twice":
                self.loop.call_at(due, success, "A")
                self.loop.call_at(due + DUPLICATE_AFTER_MS, success, "A")
            case "Success+error":
                self.loop.call_at(due, success, "A")
                self.loop.call_at(due + DUPLICATE_AFTER_MS, error, "A")
            case "Never":
                pass


@dataclass
class ReceiptRun:
    source: FaultyStore
    receipts: list[str]
    error_lines: list[str]
    ignored: list[str]
    pending_at_end: bool


def run_receipt(behaviour: str, guarded: bool) -> ReceiptRun:
    loop = Loop()
    source = FaultyStore(loop, behaviour)
    receipts: list[str] = []
    error_lines: list[str] = []

    def write_receipt(record: str) -> None:
        loop.run_step("A", CHECK_MS)
        receipts.append(f"receipt: order 42, {record}")

    def report_error(error: str) -> None:
        loop.run_step("A", CHECK_MS)
        error_lines.append(error)

    once = Once()
    on_success, on_error = write_receipt, report_error
    if guarded:
        on_success, on_error = once.wrap("success", write_receipt), once.wrap("error", report_error)
    source.get(42, on_success, on_error)
    loop.run()
    pending = not receipts and not error_lines and not loop.soon and not loop.timers
    return ReceiptRun(source, receipts, error_lines, once.ignored, pending)


def reentrant_duplicate() -> tuple[int, list[str]]:
    """A source that calls again from inside the first callback: the guard must already say 'settled'."""
    once, receipts = Once(), []

    def write_receipt(record: str) -> None:
        receipts.append(f"receipt: order 42, {record}")
        if len(receipts) == 1:
            guarded(record)  # the source delivers its duplicate before the first call has returned

    guarded = once.wrap("success", write_receipt)
    guarded(ORDERS_STORE[42])
    return len(receipts), once.ignored


# ---------------------------------------------------------------------------
# Part 3: reentrancy. A cache hit may call back inside the call ("sometimes now") or always later.
@dataclass
class CachingStore:
    loop: Loop
    defer_hits: bool
    cache: dict[int, str] = field(default_factory=lambda: {42: ORDERS_STORE[42]})
    inside_get: bool = False

    def get(self, order_id: int, on_success: Callback, on_error: Callback) -> None:
        self.inside_get = True
        if order_id in self.cache:
            if self.defer_hits:
                self.loop.call_soon(partial(on_success, self.cache[order_id]), "hit")
            else:
                on_success(self.cache[order_id])
        else:
            Services(self.loop).get(order_id, on_success, on_error)
        self.inside_get = False


@dataclass
class Request:
    order_id: int
    state: str = "NEW"
    lines: list[str] = field(default_factory=list)
    called_inside: bool = False


def run_reentrancy(order_id: int, defer_hits: bool) -> Request:
    loop = Loop()
    store = CachingStore(loop, defer_hits)
    request = Request(order_id)

    def on_found(record: str) -> None:
        request.called_inside = store.inside_get
        request.state = "DONE"
        request.lines.append("callback")

    store.get(order_id, on_found, on_found)
    request.state = "WAITING"  # the caller's next line after registering
    request.lines.append("caller")
    loop.run()
    return request


# ---------------------------------------------------------------------------
# Part 4: stack depth of a continuation chain whose source answers at once.
def frames_on_stack() -> int:
    count, frame = 0, inspect.currentframe()
    while frame is not None:
        count, frame = count + 1, frame.f_back
    return count


@dataclass
class ChainRun:
    k: int
    deferred: bool
    done: int = 0
    active: int = 0
    deepest: int = 0
    extra_frames: int = 0
    frames_before: int = 0
    error: str = ""


def run_chain(k: int, deferred: bool) -> ChainRun:
    loop = Loop(max_events=k + 1)
    chain = ChainRun(k, deferred)
    base = frames_on_stack()
    chain.frames_before = base - 1  # frames already on the stack, not counting frames_on_stack itself

    def cached_get(i: int, callback: Callback) -> None:
        if deferred:
            loop.call_soon(partial(callback, i), "line")
        else:
            callback(i)

    def on_line(i: int) -> None:
        chain.active += 1
        if chain.active > chain.deepest:
            frames = frames_on_stack() - base  # may raise RecursionError: then neither value below changes
            chain.deepest, chain.extra_frames = chain.active, frames
        chain.done += 1
        if i < k:
            cached_get(i + 1, on_line)
        chain.active -= 1

    try:
        cached_get(1, on_line)
        loop.run()
    except RecursionError as exc:
        chain.error = type(exc).__name__
    return chain


# ---------------------------------------------------------------------------
# Part 5: errors that go missing.
@dataclass
class ErrorCase:
    receipts: list[str] = field(default_factory=list)
    told: list[str] = field(default_factory=list)
    loop_log: list[str] = field(default_factory=list)


def error_first_get(loop: Loop, order_id: int, callback: Callback) -> None:
    """Node.js style: one callback, called as callback(err, result)."""
    record = ORDERS_STORE.get(order_id)
    err = None if record else f"order {order_id} not found"
    loop.call_at(loop.now + WAIT_MS["A"], partial(callback, err, record), "A")


def run_error_case(case: str) -> ErrorCase:
    loop, out = Loop(), ErrorCase()
    tell_ok = lambda summary: out.told.append(f"result: {summary}")
    tell_error = lambda error: out.told.append(f"error: {error!r}" if isinstance(error, Exception) else f"error: {error}")
    match case:
        case "error-first":
            def on_reply(err, record):  # forgot `if err: ...`
                out.receipts.append(f"order 99, {record}")
                tell_ok(record)
            error_first_get(loop, 99, on_reply)
        case "separate":
            Services(loop).get(99, lambda record: out.receipts.append(f"order 99, {record}"), tell_error)
        case "raises" | "routed":
            def on_record(record):
                try:
                    receipt = {"order": 42}["items"]  # a bug: this key is missing
                    out.receipts.append(receipt)
                    tell_ok(record)
                except Exception as exc:
                    if case == "raises":
                        raise
                    tell_error(exc)
            Services(loop).get(42, on_record, tell_error)
    loop.run()
    out.loop_log = loop.uncaught
    return out


# ---------------------------------------------------------------------------
# Part 6: real Python, local observation of ordering only.
def bad_receipt_callback() -> None:
    raise KeyError("items")


def real_python() -> list[tuple[str, list[str], str]]:
    rows: list[tuple[str, list[str], str]] = []

    async def observe() -> None:
        loop = asyncio.get_running_loop()
        log: list[str] = ["before"]
        loop.call_soon(log.append, "callback")
        log.append("after")
        await asyncio.sleep(0)
        rows.append(("asyncio loop.call_soon(cb)", log, ""))

        done = loop.create_future()
        done.set_result("2 items, packed")
        log = ["before"]
        done.add_done_callback(lambda _f: log.append("callback"))
        log.append("after")
        await asyncio.sleep(0)
        rows.append(("asyncio Future, already done", log, ""))

        messages: list[str] = []
        loop.set_exception_handler(lambda _loop, context: messages.append(context["message"]))
        loop.call_soon(bad_receipt_callback)
        await asyncio.sleep(0)
        loop.set_exception_handler(None)
        rows.append(("asyncio callback raises", [], messages[0].split(" at ")[0]))

    asyncio.run(observe())
    finished = concurrent.futures.Future()
    finished.set_result("2 items, packed")
    log = ["before"]
    finished.add_done_callback(lambda _f: log.append("callback"))
    log.append("after")
    rows.insert(2, ("concurrent.futures Future, done", log, ""))
    return rows


# ---------------------------------------------------------------------------
def trace_table(runs: dict[int, SummaryRun]) -> Table:
    width = max(len(row) for run in runs.values() for row in run.trace.values())
    table = Table(title="Part 1. One trace, all three implementations")
    table.add_column("Order", justify="right", width=5)
    table.add_column("Step", width=9)
    table.add_column("".join(f"{ms:<5}" for ms in range(0, width, 5)) + " ms", no_wrap=True)
    table.add_column("Outcome at", justify="right", width=10)
    for order_id, run in runs.items():
        rows = [row for row in STEP_ROWS if run.trace[row]]
        when, kind, _ = run.outcomes[0]
        for i, row in enumerate(rows):
            table.add_row(
                str(order_id) if i == 0 else "", STEP_ROWS[row], Text(run.trace[row]),
                f"{kind} {when}" if i == 0 else "", end_section=i == len(rows) - 1,
            )
    return table


def main() -> None:
    console = Console()
    sys.setrecursionlimit(1000)  # Python's default, stated so the chain result does not depend on a caller's setting
    critical_ms = sum(SEND_MS + WAIT_MS[s] + CHECK_MS for s in "AC") + BUILD_MS
    serial_ms = sum(SEND_MS + WAIT_MS[s] + CHECK_MS for s in "ABC") + BUILD_MS

    console.print("[bold]Callbacks for one order summary, three ways, on a virtual clock[/bold]")
    console.print(
        "Steps: A lookup (send 1, wait 3, check 1 ms), B stock (send 1, wait 2, check 1), C quote (send 1, "
        "wait 4, check 1), D build 1 ms. B and C need A; D needs B and C. One worker runs every send, check, "
        "and build; a wait needs no worker. The quote is requested before stock."
    )
    console.print(
        "Orders: 42 is found and in stock; 43 is out of stock; 44 is out of stock and has no shipping route "
        "(both B and C fail); 45's stock check reports a timeout, then its late reply arrives 2 ms later anyway "
        "(a faulty source); 99 is not found."
    )
    console.print(
        "[bold]Predict first:[/bold] (1) When does each summary complete, and how many times is the requester told about 44 and 45? "
        "(2) If the store calls back twice, how many receipts are written, with and without a once-only "
        "guard? (3) A cache hit calls back inside the call: what state does the caller end in? (4) Can a "
        "chain of 10,000 continuations that each complete at once run to the end?\n"
    )

    # Part 1 ------------------------------------------------------------------
    results = {name: {oid: run_summary(impl, oid) for oid in SUMMARY_ORDERS} for name, (impl, _) in IMPLEMENTATIONS.items()}
    nested, named, promised = results.values()
    for oid in SUMMARY_ORDERS:
        assert nested[oid].trace == named[oid].trace == promised[oid].trace, f"traces differ for {oid}"
        assert nested[oid].outcomes == named[oid].outcomes, f"outcomes differ for {oid}"
        assert [o[1:] for o in promised[oid].outcomes] == [o[1:] for o in nested[oid].outcomes]
        assert promised[oid].outcomes[0][0] >= nested[oid].outcomes[0][0], "a promise cannot report earlier"
        assert nested[oid].counts == named[oid].counts == promised[oid].counts, f"callback counts differ for {oid}"
        for runs in results.values():
            run = runs[oid]
            assert len(run.outcomes) == 1, "the summary must complete exactly once"
            extra = 1 if oid in STOCK_TIMES_OUT else 0  # the faulty stock source answers late after its timeout
            assert run.counts.invoked * 2 == run.counts.registered + 2 * extra, "each call invokes one callback"
            assert run.loop.late_ms == 0 and not run.loop.uncaught
    ok42, err43, err44, err45, err99 = (nested[oid] for oid in SUMMARY_ORDERS)
    assert ok42.outcomes[0][:2] == (critical_ms, "result") and critical_ms == 12 < serial_ms == 16
    assert err99.outcomes == [(5, "error", "order 99 not found")]
    assert all(not err99.trace[s] for s in "BCD"), "B, C, D must never start for 99"
    assert err99.counts.error_invoked == 1 and err99.counts.registered == 2
    assert err43.outcomes[0][:2] == (10, "error") and not err43.trace["D"]
    assert err43.loop.now == 11, "the quote's reply is still checked after the summary failed"
    assert err44.outcomes == [(10, "error", "order 44 out of stock")] and err44.counts.error_invoked == 2
    assert err45.outcomes == [(10, "error", "stock check for 45 timed out")] and not err45.trace["D"]
    assert err45.loop.now == 12, "the late stock reply is checked at 11-12, then refused by the failed flag"
    promise_delays = {oid: promised[oid].outcomes[0][0] - nested[oid].outcomes[0][0] for oid in SUMMARY_ORDERS}
    assert promise_delays == {42: 0, 43: 1, 44: 1, 45: 2, 99: 0}, promise_delays
    stock_first = run_summary(summary_named, 42, quote_first=False)
    assert stock_first.outcomes[0][0] == critical_ms + 1
    assert promise_contract_holds(), "a promise settles once and runs its handlers after resolve() returns"
    arrival_runs = check_every_arrival_order()
    assert arrival_runs == len(ARRIVAL_ORDERS) * len(REPLY_KINDS) ** 2 * len(IMPLEMENTATIONS) == 54

    console.print("Key: 1 = running on the worker, . = waiting for the service, blank = not started or done.")
    console.print(trace_table({oid: nested[oid] for oid in SUMMARY_ORDERS}))
    for oid in SUMMARY_ORDERS:
        when, kind, value = nested[oid].outcomes[0]
        later = f" (Promise: {when + promise_delays[oid]} ms)" if promise_delays[oid] else ""
        console.print(f"  {oid}: {kind} at {when} ms{later}: {value}")
    console.print(
        f"Critical path A C D = {critical_ms} ms; all four steps in a row = {serial_ms} ms. Requesting stock "
        f"before the quote delays C's send by 1 ms: order 42 completes at {stock_first.outcomes[0][0]} ms."
    )

    counts = Table(title="Part 1. Callback count per order (same in all three)")
    for column, width in (("Order", 5), ("Registered", 10), ("Invoked", 7), ("Error callbacks invoked", 9),
                          ("then handlers (Promise)", 9)):
        counts.add_column(column, justify="right", width=width)
    for oid in SUMMARY_ORDERS:
        run = nested[oid]
        counts.add_row(str(oid), str(run.counts.registered), str(run.counts.invoked), str(run.counts.error_invoked),
                       str(promised[oid].loop.then_handlers))
    console.print(counts)

    shapes = {name: code_shape(functions) for name, (_, functions) in IMPLEMENTATIONS.items()}
    promise_lines = code_shape([Promise, all_of, from_callbacks])[0]
    assert shapes["Nested"][1] == 2 and shapes["Named"][1] == shapes["Promise"][1] == 0
    assert shapes["Nested"][2] > shapes["Named"][2] > shapes["Promise"][2] == 0
    shape_table = Table(title="Part 1. Error count and code shape")
    for column, width in (("Code", 8), ("Lines", 5), ("Nesting", 7), ("Error spots", 6)):
        shape_table.add_column(column, justify="left" if column == "Code" else "right", width=width)
    for name in IMPLEMENTATIONS:
        lines, depth, spots = shapes[name]
        shape_table.add_row(name, str(lines), str(depth), str(spots))
    console.print(shape_table)
    console.print(
        "Lines = non-blank, non-comment lines of every function and class the summary needs beyond the "
        "callback API (Named includes SummaryState). Nesting = how many functions deep the deepest function "
        "is defined (a top-level function is 0). Error spots = error handlers plus 'already failed?' checks. "
        "The Promise class (asserted: it settles once and runs handlers after resolve() returns), all_of, and "
        f"the from_callbacks adapter add {promise_lines} more lines, written once for every caller."
    )
    console.print(
        f"Every arrival order ({arrival_runs} runs): B's and C's replies arrive in either order, each ok, an "
        "error, or an error followed by a late success. All three versions reported exactly one outcome every "
        "time: the first error to arrive, or the result."
    )

    # Part 2 ------------------------------------------------------------------
    behaviours = ("Correct", "Calls twice", "Success+error", "Never")
    receipt_runs = {(b, g): run_receipt(b, g) for b in behaviours for g in (False, True)}
    for (behaviour, guarded), run in receipt_runs.items():
        delivered = len(run.receipts) + len(run.error_lines)
        assert delivered == (0 if behaviour == "Never" else 1 if guarded or behaviour == "Correct" else 2)
        assert run.pending_at_end == (behaviour == "Never")
        assert len(run.ignored) == (1 if guarded and behaviour in ("Calls twice", "Success+error") else 0)
    assert len(receipt_runs[("Calls twice", False)].receipts) == 2
    assert len(receipt_runs[("Calls twice", True)].receipts) == 1
    assert receipt_runs[("Success+error", True)].error_lines == []
    reentrant_receipts, reentrant_ignored = reentrant_duplicate()
    assert reentrant_receipts == 1 and reentrant_ignored == ["success after success"]

    console.print("\n[bold]Part 2. Once-only contract: step A alone, a receipt line on success[/bold]")
    console.print(
        f"Faulty sources call the second time {DUPLICATE_AFTER_MS} ms after the first. The guard records the "
        "first completion before calling through, and ignores and reports every later call."
    )
    once_table = Table(title="Receipts for order 42 from four sources")
    for column, width in (
        ("Source", 13), ("Guard", 5), ("Calls ok/err", 6), ("Receipts", 8),
        ("Error lines", 6), ("Ignored", 7), ("At the end", 10),
    ):
        once_table.add_column(column, justify="left" if column in ("Source", "Guard", "At the end") else "right",
                              width=width)
    for (behaviour, guarded), run in receipt_runs.items():
        delivered = len(run.receipts) + len(run.error_lines)
        end = "stuck" if run.pending_at_end else "done" if delivered == 1 else "done twice"
        once_table.add_row(
            behaviour if not guarded else "", "yes" if guarded else "no",
            f"{run.source.success_calls}/{run.source.error_calls}", str(len(run.receipts)), str(len(run.error_lines)), str(len(run.ignored)),
            end, end_section=guarded,
        )
    console.print(once_table)
    console.print("Stuck = no event left that could complete the lookup; only a deadline (AP 2.3) can end it.")
    console.print(
        f"A duplicate delivered from inside the first callback, before it returns: {reentrant_receipts} "
        f"receipt, {len(reentrant_ignored)} ignored, because the guard records completion before calling through."
    )

    # Part 3 ------------------------------------------------------------------
    reentrancy = {(oid, d): run_reentrancy(oid, d) for d in (False, True) for oid in (42, 43)}
    assert reentrancy[(42, False)].called_inside and reentrancy[(42, False)].state == "WAITING"
    assert reentrancy[(42, False)].lines == ["callback", "caller"]
    for key, request in reentrancy.items():
        if key != (42, False):
            assert not request.called_inside and request.state == "DONE" and request.lines == ["caller", "callback"]
    console.print("\n[bold]Part 3. Reentrancy: the caller sets state = WAITING on the line after get()[/bold]")
    console.print("The callback sets state = DONE. Order 42 is in the cache; 43 is not.")
    re_table = Table(title="Sometimes now vs always later")
    for column, width in (("Source", 20), ("Order", 7), ("Callback inside get()", 9), ("Lines ran", 17),
                          ("State at end", 7)):
        re_table.add_column(column, justify="right" if column == "Order" else "left", width=width)
    for (oid, deferred), request in reentrancy.items():
        re_table.add_row(
            ("Always later" if deferred else "Sometimes now") if oid == 42 else "",
            f"{oid} {'hit' if oid == 42 else 'miss'}", "yes" if request.called_inside else "no",
            ", ".join(request.lines), request.state, end_section=oid == 43,
        )
    console.print(re_table)

    # Part 4 ------------------------------------------------------------------
    chains = [run_chain(CHAIN_SHORT, False), run_chain(CHAIN_SHORT, True),
              run_chain(CHAIN_LONG, False), run_chain(CHAIN_LONG, True)]
    short_now, short_later, long_now, long_later = chains
    assert short_now.deepest == CHAIN_SHORT and short_now.extra_frames == 2 * CHAIN_SHORT and not short_now.error
    assert short_later.deepest == long_later.deepest == 1 and short_later.extra_frames == long_later.extra_frames
    assert long_now.error == "RecursionError" and 0 < long_now.done < CHAIN_LONG
    assert long_later.done == CHAIN_LONG and not long_later.error
    assert long_now.deepest == long_now.done and long_now.extra_frames == 2 * long_now.done
    limit, before = sys.getrecursionlimit(), long_now.frames_before
    last_link = (limit - 2 - before) // 2  # link j needs before + 2j + 1 frames, and that must stay below the limit
    assert long_now.done == last_link, (long_now.done, last_link)
    console.print(
        f"\n[bold]Part 4. Stack depth: a chain of K continuations whose source answers at once[/bold]"
    )
    console.print(f"Python's recursion limit here: {sys.getrecursionlimit()} frames.")
    depth_table = Table(title="Each continuation calls the next, or the loop does")
    for column, width in (("Who calls the next", 19), ("K", 6), ("Most active at once", 8),
                          ("Extra Python frames", 7), ("Outcome", 24)):
        depth_table.add_column(column, justify="left" if column in ("Who calls the next", "Outcome") else "right",
                               width=width)
    for chain in chains:
        outcome = f"{chain.error} after {chain.done:,}" if chain.error else f"all {chain.done:,} done"
        depth_table.add_row(
            "The loop (deferred)" if chain.deferred else "The continuation", f"{chain.k:,}", str(chain.deepest),
            str(chain.extra_frames), outcome,
        )
    console.print(depth_table)
    console.print(
        f"Link j needs {before} + 2j + 1 frames: {before} already on the stack when the chain starts, 2 per link "
        f"(on_line and cached_get), and 1 for the call that measures. CPython refuses a call that would bring the stack to "
        f"{limit} frames, so the last link to finish is ({limit} - 2 - {before}) // 2 = {last_link}. A deeper starting "
        "stack gives a smaller number."
    )

    # Part 5 ------------------------------------------------------------------
    cases = {c: run_error_case(c) for c in ("error-first", "separate", "raises", "routed")}
    assert cases["error-first"].receipts == ["order 99, None"] and cases["error-first"].told == ["result: None"]
    assert cases["separate"].receipts == [] and cases["separate"].told == ["error: order 99 not found"]
    assert cases["raises"].told == [] and len(cases["raises"].loop_log) == 1
    assert len(cases["routed"].told) == 1 and cases["routed"].told[0].startswith("error") and not cases["routed"].loop_log
    console.print("\n[bold]Part 5. Errors that go missing[/bold]")
    err_table = Table(title="Where an error ends up")
    for column, width in (("Case", 24), ("Order", 5), ("Receipts", 14), ("Requester was told", 17),
                          ("Loop log", 6)):
        err_table.add_column(column, justify="right" if column in ("Order", "Loop log") else "left", width=width)
    labels = {
        "error-first": ("callback(err, result), err not checked", 99),
        "separate": ("on_success / on_error", 99),
        "raises": ("success callback raises, not routed", 42),
        "routed": ("success callback raises, routed", 42),
    }
    for case, out in cases.items():
        label, oid = labels[case]
        err_table.add_row(label, str(oid), "; ".join(out.receipts) or "none", "; ".join(out.told) or "nothing",
                          str(len(out.loop_log)))
    console.print(err_table)
    console.print(f"Loop log: {cases['raises'].loop_log[0]}")

    # Part 6 ------------------------------------------------------------------
    observed = real_python()
    by_api = {api: (log, message) for api, log, message in observed}
    assert by_api["asyncio loop.call_soon(cb)"][0] == ["before", "after", "callback"]
    assert by_api["asyncio Future, already done"][0] == ["before", "after", "callback"]
    assert by_api["concurrent.futures Future, done"][0] == ["before", "callback", "after"]
    assert by_api["asyncio callback raises"][1] == "Exception in callback bad_receipt_callback()"
    console.print(
        f"\n[bold]Part 6. Real Python: when does a registered callback run?[/bold]"
    )
    real_table = Table(title="Registering a callback, then the caller's next line")
    real_table.add_column("API", width=31)
    real_table.add_column("Order the lines ran", width=24)
    real_table.add_column("Inside?", width=7)
    for api, log, message in observed:
        if message:
            real_table.add_row(api, "loop reported:", "")
            real_table.add_row("", message, "", end_section=True)
        else:
            real_table.add_row(api, ", ".join(log), "yes" if log.index("callback") < log.index("after") else "no")
    console.print(real_table)
    console.print(
        f"\n[bold]Local observation (Windows, CPython {sys.version.split()[0]}).[/bold] Part 6's orderings and "
        "Part 4's RecursionError come from the real runtime; their order is what the APIs promise, and no time "
        "was measured."
    )
    console.print(
        "[bold]Deterministic model.[/bold] Parts 1-5 run on a virtual clock with invented costs; the services, "
        "the faulty sources, and the event loop are simulated. Not measured: real elapsed time, real services "
        "or networks, memory per callback, or how any other runtime orders its callbacks."
    )

    console.print("\n[bold yellow]Key Architect Insight[/bold yellow]")
    console.print(
        f"Nested, named, and promise-style code gave the same traces, callback counts, and one outcome per order; "
        f"they differ in shape (nesting {shapes['Nested'][1]} / {shapes['Named'][1]} / {shapes['Promise'][1]}, "
        f"error spots {shapes['Nested'][2]} / {shapes['Named'][2]} / {shapes['Promise'][2]}), and the promise "
        f"reports errors up to {max(promise_delays.values())} ms later because each then step waits for a loop turn."
    )
    console.print(
        f"A source that calls twice wrote {len(receipt_runs[('Calls twice', False)].receipts)} receipts until a "
        "once-only guard at the boundary cut it to 1; a source that never calls stays stuck without a deadline."
    )
    console.print(
        f"Calling back inside the call left the caller in {reentrancy[(42, False)].state}, and a chain of "
        f"{CHAIN_LONG:,} immediate continuations hit {long_now.error}; deferring every callback to the loop fixed "
        "both."
    )


if __name__ == "__main__":
    main()
