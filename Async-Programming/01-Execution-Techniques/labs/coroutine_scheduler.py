r"""Callback, future, coroutine: one event sequence written three ways.

Three order-summary requests (orders 42, 99, and 43; lookup, stock check,
shipping quote, then build the summary) run on one worker and one tiny
virtual-clock scheduler. The same steps are written three ways: (1) nested
callbacks, (2) a minimal future with `then`, and (3) a real Python `async def`
that awaits the same minimal future, driven by a tiny task with `coro.send()`.
The lab asserts identical logs, traces, and completion order, then opens the
coroutine object step by step, shows when an `await` really gives up the
worker, and shows what a blocking call inside `async def` does to another task.

Both: a deterministic model (virtual clock, simulated dependencies, no asyncio
in the model) plus a local observation of real asyncio on this host that checks
ordering only, never timing.

Run from the workspace root on Windows:
    .\.venv\Scripts\python.exe .\Async-Programming\01-Execution-Techniques\labs\coroutine_scheduler.py
"""

import asyncio
import dis
import gc
import heapq
import inspect
import platform
import time
import warnings
from collections.abc import Callable, Coroutine, Generator
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from rich.console import Console
from rich.table import Table
from rich.text import Text

SEND_MS = 1
CHECK_MS = 1
BUILD_MS = 1
WAIT_MS = {"orders store": 3, "stock service": 2, "shipping service": 4}
REPLIES = {
    "orders store": {42: "2 items", 43: "3 items"},  # order 99 is missing
    "stock service": {42: "in stock", 43: "in stock"},
    "shipping service": {42: "ships in 2 days", 43: "ships in 3 days"},
}
ARRIVALS = ((42, 0), (99, 1), (43, 2))
CACHE = {42: "2 items"}
BLOCK_MS = 5
HEARTBEATS = 6
REAL_WAIT_S = 0.05
REAL_HEARTBEATS = 3
MAX_EVENTS = 200

RUN, WAITING, READY, HELD = "1", ".", "-", "#"
PENDING, FULFILLED, REJECTED = "pending", "fulfilled", "rejected"

type Outcome = tuple[str, str]


class OrderNotFound(Exception):
    """The orders store has no record for this order."""


class Future:
    """A minimal future: pending until settled once, with callbacks and `then` chaining."""

    def __init__(self, label: str = "") -> None:
        self.label = label
        self.state = PENDING
        self.value: Any = None
        self.error: Exception | None = None
        self._callbacks: list[Callable[[Future], None]] = []

    @property
    def done(self) -> bool:
        return self.state != PENDING

    def set_result(self, value: Any) -> None:
        self._settle(FULFILLED, value, None)

    def set_error(self, error: Exception) -> None:
        self._settle(REJECTED, None, error)

    def _settle(self, state: str, value: Any, error: Exception | None) -> None:
        assert self.state == PENDING, f"future {self.label!r} settled twice"
        self.state, self.value, self.error = state, value, error
        callbacks, self._callbacks = self._callbacks, []
        for callback in callbacks:  # this model runs them at once; asyncio schedules them for a later loop turn
            callback(self)

    def add_done_callback(self, callback: Callable[[Future], None]) -> None:
        if self.done:
            callback(self)
        else:
            self._callbacks.append(callback)

    def copy_outcome_from(self, source: Future) -> None:
        if source.error is not None:
            self.set_error(source.error)
        else:
            self.set_result(source.value)

    def then(self, fn: Callable[[Any], Any]) -> Future:
        """Run fn on this future's value; return a future for fn's outcome (flattening a returned future)."""
        following = Future(f"then({fn.__name__})")

        def step(source: Future) -> None:
            if source.error is not None:
                following.set_error(source.error)
                return
            try:
                out = fn(source.value)
            except OrderNotFound as exc:
                following.set_error(exc)
                return
            if isinstance(out, Future):
                out.add_done_callback(following.copy_outcome_from)
            else:
                following.set_result(out)

        self.add_done_callback(step)
        return following

    def outcome(self) -> Outcome:
        assert self.done
        return ("error", str(self.error)) if self.error is not None else ("result", self.value)

    def __await__(self) -> Generator[Future, Any, Any]:
        # The awaitable protocol: `await fut` runs this generator. It suspends (yields itself to the task)
        # only while the future is pending; a settled future hands back its outcome with no yield at all.
        if not self.done:
            return (yield self)
        if self.error is not None:
            raise self.error
        return self.value


@dataclass(order=True)
class Event:
    due: int
    seq: int
    action: Callable[[], None] = field(compare=False)
    who: int | None = field(compare=False, default=None)


class Task(Future):
    """A coroutine wrapped so the scheduler runs it: the task resumes the coroutine with send() or throw()."""

    def __init__(self, coro: Coroutine[Any, Any, Any], desk: Desk, at: int) -> None:
        super().__init__(coro.__qualname__)
        self.coro = coro
        self.suspensions = 0
        desk.call_at(at, self.step)  # lazy start: nothing in the body runs until the scheduler takes this event

    def step(self, value: Any = None, error: Exception | None = None) -> None:
        try:
            awaited = self.coro.send(value) if error is None else self.coro.throw(error)
        except StopIteration as finished:
            self.set_result(finished.value)
            return
        except OrderNotFound as exc:
            self.set_error(exc)
            return
        assert isinstance(awaited, Future), f"a task can only wait for a Future, got {awaited!r}"
        self.suspensions += 1
        awaited.add_done_callback(self.wakeup)

    def wakeup(self, awaited: Future) -> None:
        if awaited.error is not None:
            self.step(error=awaited.error)
        else:
            self.step(awaited.value)


class Desk:
    """The model scheduler: one worker, a virtual clock, and an event queue ordered by (due time, sequence)."""

    def __init__(self) -> None:
        self.now = 0
        self.queue: list[Event] = []
        self.seq = 0
        self.events_run = 0
        self.marks: dict[int, dict[int, str]] = {}
        self.log: list[str] = []
        self.finished: list[tuple[int, int, Outcome]] = []

    def call_at(self, due: int, action: Callable[[], None], who: int | None = None) -> None:
        assert due >= self.now, "the virtual clock never runs backwards"
        heapq.heappush(self.queue, Event(due, self.seq, action, who))
        self.seq += 1

    def mark(self, who: int, start: int, end: int, mark: str) -> None:
        for ms in range(start, end):
            self.marks.setdefault(who, {})[ms] = mark

    def run(self, who: int, ms: int, what: str, mark: str = RUN) -> None:
        self.log.append(f"{self.now:>2} ms {who}: {what}")
        self.mark(who, self.now, self.now + ms, mark)
        self.now += ms

    def request(self, who: int, dependency: str, on_reply: Callable[[str | None], None]) -> None:
        """The callback primitive: send the request (1 ms), free the worker, call on_reply when the reply is due."""
        self.run(who, SEND_MS, f"send to {dependency}")
        due = self.now + WAIT_MS[dependency]
        self.mark(who, self.now, due, WAITING)
        reply = REPLIES[dependency].get(who)
        self.call_at(due, partial(on_reply, reply), who)

    def fetch(self, who: int, dependency: str) -> Future:
        """The future primitive: the same request, with a future that the reply event settles."""
        future = Future(f"{dependency} {who}")
        self.request(who, dependency, future.set_result)
        return future

    def sleep(self, ms: int) -> Future:
        future = Future(f"sleep {ms}")
        self.call_at(self.now + ms, partial(future.set_result, None))
        return future

    def create_task(self, coro: Coroutine[Any, Any, Any], at: int | None = None) -> Task:
        return Task(coro, self, self.now if at is None else at)

    def finish(self, who: int, outcome: Outcome) -> None:
        self.log.append(f"{self.now:>2} ms {who}: done, {outcome[0]}: {outcome[1]}")
        self.finished.append((who, self.now, outcome))

    def run_one(self) -> None:
        event = heapq.heappop(self.queue)
        self.events_run += 1
        assert self.events_run <= MAX_EVENTS, "the model did not finish"
        if event.who is not None and event.due < self.now:  # a reply that waited for the busy worker
            self.mark(event.who, event.due, self.now, READY)
        self.now = max(self.now, event.due)
        event.action()

    def run_until_idle(self) -> None:
        while self.queue:
            self.run_one()

    def trace(self, who: int) -> str:
        marks = self.marks.get(who, {})
        return "".join(marks.get(ms, " ") for ms in range(max(marks) + 1)) if marks else ""


def check_record(desk: Desk, who: int, reply: str | None) -> str:
    desk.run(who, CHECK_MS, "check orders store reply")
    if reply is None:
        raise OrderNotFound(f"order {who} not found")
    return reply


def check(desk: Desk, who: int, reply: str | None, dependency: str) -> str:
    desk.run(who, CHECK_MS, f"check {dependency} reply")
    assert reply is not None
    return reply


def build_summary(desk: Desk, who: int, record: str, stock: str, quote: str) -> str:
    desk.run(who, BUILD_MS, "build summary")
    return f"{record}, {stock}, {quote}"


# Form 1: callbacks. Each next step is a function handed to the request; the saved values live in closures.
def summary_with_callbacks(order_id: int, desk: Desk, done: Callable[[Outcome], None]) -> None:
    def after_lookup(reply: str | None) -> None:
        try:
            record = check_record(desk, order_id, reply)
        except OrderNotFound as exc:
            done(("error", str(exc)))
            return

        def after_stock(reply: str | None) -> None:
            stock = check(desk, order_id, reply, "stock service")

            def after_quote(reply: str | None) -> None:
                quote = check(desk, order_id, reply, "shipping service")
                done(("result", build_summary(desk, order_id, record, stock, quote)))

            desk.request(order_id, "shipping service", after_quote)

        desk.request(order_id, "stock service", after_stock)

    desk.request(order_id, "orders store", after_lookup)


# Form 2: futures. Each step is chained with then(); the saved values live where you put them (a dict).
def summary_with_futures(order_id: int, desk: Desk) -> Future:
    saved: dict[str, str] = {}

    def after_lookup(reply: str | None) -> Future:
        saved["record"] = check_record(desk, order_id, reply)
        return desk.fetch(order_id, "stock service")

    def after_stock(reply: str | None) -> Future:
        saved["stock"] = check(desk, order_id, reply, "stock service")
        return desk.fetch(order_id, "shipping service")

    def after_quote(reply: str | None) -> str:
        quote = check(desk, order_id, reply, "shipping service")
        return build_summary(desk, order_id, saved["record"], saved["stock"], quote)

    return desk.fetch(order_id, "orders store").then(after_lookup).then(after_stock).then(after_quote)


# Form 3: a coroutine. Reads top to bottom; the saved values are its local variables, kept in its frame.
async def summary_coroutine(order_id: int, desk: Desk) -> str:
    record = check_record(desk, order_id, await desk.fetch(order_id, "orders store"))
    stock = check(desk, order_id, await desk.fetch(order_id, "stock service"), "stock service")
    quote = check(desk, order_id, await desk.fetch(order_id, "shipping service"), "shipping service")
    return build_summary(desk, order_id, record, stock, quote)


def finish_future(desk: Desk, order_id: int, future: Future) -> None:
    desk.finish(order_id, future.outcome())


def start_with_futures(order_id: int, desk: Desk) -> None:
    summary_with_futures(order_id, desk).add_done_callback(partial(finish_future, desk, order_id))


def run_form(form: str, arrivals: tuple[tuple[int, int], ...] = ARRIVALS) -> Desk:
    desk = Desk()
    for order_id, at in arrivals:
        match form:
            case "Callbacks":
                desk.call_at(at, partial(summary_with_callbacks, order_id, desk, partial(desk.finish, order_id)))
            case "Futures":
                desk.call_at(at, partial(start_with_futures, order_id, desk))
            case "Coroutines":
                task = desk.create_task(summary_coroutine(order_id, desk), at=at)
                task.add_done_callback(partial(finish_future, desk, order_id))
    assert desk.log == [], "starting a form must not run any step before the scheduler does"
    desk.run_until_idle()
    return desk


def functions_and_depth(fn: Callable[..., Any]) -> tuple[int, int]:
    """Count the functions written inside fn's source (fn included) and how deeply they nest."""

    def walk(code: Any, depth: int) -> tuple[int, int]:
        count, deepest = 1, depth
        for const in code.co_consts:
            if inspect.iscode(const) and const.co_name != "__annotate__":  # 3.14 compiles annotations to helpers
                sub_count, sub_depth = walk(const, depth + 1)
                count, deepest = count + sub_count, max(deepest, sub_depth)
        return count, deepest

    return walk(fn.__code__, 0)


# ---------- When does an await give up the worker? ----------


async def cached_lookup(order_id: int) -> str:
    return CACHE[order_id]  # no await inside: this coroutine never suspends


async def three_steps(name: str, order: list[str], helper: Callable[[], Any]) -> None:
    for i in range(1, 4):
        order.append(f"{name}{i}")
        await helper()


def settled_future_model() -> Future:
    future = Future("settled")
    future.set_result(CACHE[42])
    return future


def model_yield_order(kind: str) -> tuple[list[str], int]:
    desk, order = Desk(), []
    helpers: dict[str, Callable[[], Any]] = {
        "cached": partial(cached_lookup, 42),
        "settled": settled_future_model,
        "sleep0": partial(desk.sleep, 0),
    }
    task_a = desk.create_task(three_steps("A", order, helpers[kind]))
    desk.create_task(three_steps("B", order, helpers[kind]))
    desk.run_until_idle()
    return order, task_a.suspensions


async def real_yield_order(kind: str) -> list[str]:
    order: list[str] = []
    loop = asyncio.get_running_loop()

    def settled_future_real() -> asyncio.Future[str]:
        future = loop.create_future()
        future.set_result(CACHE[42])
        return future

    helpers: dict[str, Callable[[], Any]] = {
        "cached": partial(cached_lookup, 42),
        "settled": settled_future_real,
        "sleep0": partial(asyncio.sleep, 0),
    }
    task_a = asyncio.create_task(three_steps("A", order, helpers[kind]))
    task_b = asyncio.create_task(three_steps("B", order, helpers[kind]))
    await task_a
    await task_b
    return order


def b_turns_inside_a(order: list[str]) -> int:
    first, last = order.index("A1"), order.index("A3")
    return sum(step.startswith("B") for step in order[first:last])


# ---------- Blocking code inside a coroutine ----------


async def model_waiter(desk: Desk, log: list[str], blocking: bool) -> None:
    log.append("A starts")
    if blocking:
        desk.run(0, BLOCK_MS, "wait while holding the worker (like time.sleep)", mark=HELD)
    else:
        await desk.sleep(BLOCK_MS)
    log.append("A ends")


async def model_heartbeat(desk: Desk, log: list[str], tick_times: list[int]) -> None:
    for _ in range(HEARTBEATS):
        log.append("tick")
        tick_times.append(desk.now)
        await desk.sleep(1)


def model_blocking(blocking: bool) -> tuple[int, int, int]:
    """Returns (heartbeat ticks while A waited, first tick time, latest tick's lateness) on the virtual clock."""
    desk, log, tick_times = Desk(), [], []
    desk.create_task(model_waiter(desk, log, blocking))
    desk.create_task(model_heartbeat(desk, log, tick_times))
    desk.run_until_idle()
    during = log[log.index("A starts"):log.index("A ends")].count("tick")
    lateness = max(t - i for i, t in enumerate(tick_times))
    assert len(tick_times) == HEARTBEATS
    return during, tick_times[0], lateness


async def real_waiter(log: list[str], blocking: bool) -> None:
    log.append("A starts")
    if blocking:
        time.sleep(REAL_WAIT_S)  # a blocking call: the loop's only thread stays inside it
    else:
        await asyncio.sleep(REAL_WAIT_S)
    log.append("A ends")


async def real_heartbeat(log: list[str]) -> None:
    for _ in range(REAL_HEARTBEATS):
        log.append("tick")
        await asyncio.sleep(0)


async def real_blocking(blocking: bool) -> int:
    log: list[str] = []
    waiter = asyncio.create_task(real_waiter(log, blocking))
    heartbeat = asyncio.create_task(real_heartbeat(log))
    await waiter
    await heartbeat
    assert log.count("tick") == REAL_HEARTBEATS
    return log[log.index("A starts"):log.index("A ends")].count("tick")


# ---------- Lazy and eager start in real asyncio ----------


async def job(started: list[str], tag: str) -> str:
    started.append(tag)
    await asyncio.sleep(0)
    return tag


async def start_probe() -> tuple[dict[str, tuple[bool, bool]], str, bool]:
    """For each way to start a coroutine: did its body start before the call returned, and after one loop turn?"""
    rows: dict[str, tuple[bool, bool]] = {}
    started: list[str] = []

    coro = job(started, "plain")
    state = inspect.getcoroutinestate(coro)
    before = "plain" in started
    await asyncio.sleep(0)
    rows["coro = job()"] = (before, "plain" in started)
    coro.close()  # closed before it ever ran, so it is not reported as never awaited

    task = asyncio.create_task(job(started, "task"))
    before = "task" in started
    await asyncio.sleep(0)
    rows["asyncio.create_task(job())"] = (before, "task" in started)
    await task

    loop = asyncio.get_running_loop()
    loop.set_task_factory(asyncio.eager_task_factory)
    try:
        eager = asyncio.create_task(job(started, "eager"))
        before = "eager" in started
        never_suspends = asyncio.create_task(cached_lookup(42))
        done_at_once = never_suspends.done()
        await asyncio.sleep(0)
        rows["create_task, eager_task_factory"] = (before, "eager" in started)
        await eager
    finally:
        loop.set_task_factory(None)

    one = asyncio.create_task(job(started, "one"), eager_start=True)  # Python 3.14: eager for one task
    before = "one" in started
    await asyncio.sleep(0)
    rows["create_task(eager_start=True)"] = (before, "one" in started)
    await one
    return rows, state, done_at_once


def never_awaited_warning() -> list[str]:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        coro = job([], "dropped")
        del coro
        gc.collect()
    return [f"{w.category.__name__}: {w.message}" for w in caught]


async def loop_name() -> str:
    return type(asyncio.get_running_loop()).__name__


# ---------- Opening the coroutine object ----------


def locals_text(values: dict[str, Any]) -> str:
    return ", ".join(name if name == "desk" else f"{name}={value!r}" for name, value in values.items())


def coroutine_anatomy() -> tuple[list[tuple[str, str, str, str]], Outcome]:
    source_lines, first_line = inspect.getsourcelines(summary_coroutine)
    await_lines = [first_line + i for i, line in enumerate(source_lines) if "await " in line]
    rows: list[tuple[str, str, str, str]] = []
    desk = Desk()

    def snapshot(step: str) -> None:
        state = inspect.getcoroutinestate(coro)
        if state == inspect.CORO_SUSPENDED:
            state += f" at await {await_lines.index(coro.cr_frame.f_lineno) + 1}"
        kept = "no frame" if coro.cr_frame is None else locals_text(dict(inspect.getcoroutinelocals(coro)))
        sent = sum("send to" in entry for entry in desk.log)
        rows.append((step, state, kept, str(sent)))

    coro = summary_coroutine(42, desk)
    snapshot("called")
    assert desk.log == [] and inspect.getcoroutinestate(coro) == inspect.CORO_CREATED
    awaited = coro.send(None)
    snapshot("send(None)")
    outcome: Outcome | None = None
    while outcome is None:
        assert isinstance(awaited, Future) and not awaited.done
        while not awaited.done:
            desk.run_one()
        reply = awaited.value
        try:
            awaited = coro.send(reply)
        except StopIteration as finished:
            outcome = ("result", finished.value)
        snapshot(f"send({reply!r})")
    return rows, outcome


def main() -> None:
    console = Console()
    console.print("[bold]Callback, future, coroutine: one event sequence, three ways to write it[/bold]")
    console.print(
        f"Order summary: A lookup (orders store), B stock check, C shipping quote, then D build. "
        f"Each request: send {SEND_MS} ms, wait (store {WAIT_MS['orders store']}, stock "
        f"{WAIT_MS['stock service']}, shipping {WAIT_MS['shipping service']} ms), check {CHECK_MS} ms; "
        f"build {BUILD_MS} ms. Written as plain sequential awaits, so B and C do not overlap."
    )
    console.print(
        "Orders 42, 99, 43 arrive at 0, 1, 2 ms; 99 is missing. One worker. Scheduler: earliest due "
        "event first; events due at the same time in the order they were added."
    )
    console.print(
        "[bold]Predict first:[/bold] in which order do the three summaries finish, and does the answer "
        "change between callbacks, futures, and coroutines? When A awaits a coroutine that never "
        "suspends, does B get a turn?\n"
    )

    forms = ("Callbacks", "Futures", "Coroutines")
    desks = {form: run_form(form) for form in forms}
    alone = {
        form: {order_id: run_form(form, ((order_id, 0),)).finished[0][1] for order_id, _ in ARRIVALS} for form in forms
    }
    reference = desks["Callbacks"]
    for form in forms:
        desk = desks[form]
        assert desk.log == reference.log, f"{form} logged a different event sequence"
        assert desk.marks == reference.marks, f"{form} drew a different trace"
        assert desk.finished == reference.finished, f"{form} finished differently"
        assert alone[form] == alone["Callbacks"]
        assert len({who for who, _, _ in desk.finished}) == len(ARRIVALS), "every order completes exactly once"
    order_ids = [who for who, _, _ in reference.finished]
    done_at = {who: at for who, at, _ in reference.finished}
    outcome_of = {who: outcome for who, _, outcome in reference.finished}
    alone_ms = alone["Callbacks"]
    full_ms = SEND_MS * 3 + sum(WAIT_MS.values()) + CHECK_MS * 3 + BUILD_MS
    assert alone_ms[42] == alone_ms[43] == full_ms
    assert alone_ms[99] == SEND_MS + WAIT_MS["orders store"] + CHECK_MS
    assert outcome_of[99] == ("error", "order 99 not found")
    assert all(done_at[o] >= arrive + alone_ms[o] for o, arrive in ARRIVALS)
    arrival_order = [o for o, _ in ARRIVALS]
    assert order_ids != arrival_order, "with these waits the completion order differs from the arrival order"
    for who in done_at:
        trace = reference.trace(who)
        running = trace.count(RUN)
        assert running == (SEND_MS + CHECK_MS if who == 99 else SEND_MS * 3 + CHECK_MS * 3 + BUILD_MS)
        arrive = dict(ARRIVALS)[who]
        assert trace.count(READY) == done_at[who] - arrive - alone_ms[who], "lateness = time a reply sat ready"
    for ms in range(max(done_at.values())):
        assert sum(reference.marks[who].get(ms) == RUN for who in done_at) <= 1, "one worker runs one step at a time"

    console.print(
        "Key: 1 = running on the worker, . = waiting for a dependency, - = reply here but the worker is "
        "busy, blank = done or not started yet."
    )
    longest = max(done_at.values())
    traces = Table(title="Three summaries: identical in all three forms (asserted)")
    traces.add_column("Order", justify="right", width=5)
    traces.add_column("".join(f"{ms:<5}" for ms in range(0, longest, 5)) + "ms", no_wrap=True)
    traces.add_column("Arrives", justify="right", width=7)
    traces.add_column("Alone", justify="right", width=5)
    traces.add_column("Done at", justify="right", width=7)
    for order_id, at in ARRIVALS:
        traces.add_row(str(order_id), Text(reference.trace(order_id)), str(at), str(alone_ms[order_id]),
                       str(done_at[order_id]))
    console.print(traces)
    for who in order_ids:
        console.print(f"  {who} done at {done_at[who]} ms, {outcome_of[who][0]}: {outcome_of[who][1]}")

    shapes = {
        "Callbacks": (summary_with_callbacks, "closures of nested functions"),
        "Futures": (summary_with_futures, "a dict the code fills in"),
        "Coroutines": (summary_coroutine, "the coroutine's frame"),
    }
    counted = {form: functions_and_depth(fn) for form, (fn, _) in shapes.items()}
    assert counted["Coroutines"] == (1, 0)
    assert counted["Callbacks"][1] > counted["Futures"][1] > counted["Coroutines"][1]
    compare = Table(title="Same events, three ways of writing them")
    compare.add_column("Form", width=10)
    compare.add_column("Done order", width=10)
    compare.add_column("Log lines", justify="right", width=5)
    compare.add_column("Functions", justify="right", width=9)
    compare.add_column("Nesting", justify="right", width=7)
    compare.add_column("Saved values live in", width=20)
    for form in forms:
        finished = ", ".join(str(who) for who, _, _ in desks[form].finished)
        functions, depth = counted[form]
        compare.add_row(form, finished, str(len(desks[form].log)), str(functions), str(depth), shapes[form][1])
    console.print(compare)
    console.print("Functions = functions written for one summary; Nesting = how deep they sit inside each other.")

    anatomy_rows, anatomy_outcome = coroutine_anatomy()
    assert anatomy_outcome == outcome_of[42]
    states = [state.split(" at ")[0] for _, state, _, _ in anatomy_rows]
    assert states == ["CORO_CREATED"] + ["CORO_SUSPENDED"] * 3 + ["CORO_CLOSED"]
    assert [sent for *_, sent in anatomy_rows] == ["0", "1", "2", "3", "3"]
    assert "record=" in anatomy_rows[2][2] and "stock=" in anatomy_rows[3][2], "locals survive suspension"
    assert anatomy_rows[-1][2] == "no frame"
    anatomy = Table(title="Order 42's coroutine object, opened step by step")
    anatomy.add_column("Step", width=17)
    anatomy.add_column("getcoroutinestate", width=17)
    anatomy.add_column("Local variables kept in its frame", width=26)
    anatomy.add_column("Sent", justify="right", width=4)
    for step, state, local_values, sent in anatomy_rows:
        anatomy.add_row(step, state, local_values, sent)
    console.print(anatomy)
    ops = [ins.opname for ins in dis.get_instructions(summary_coroutine)]
    awaits = sum(" await " in line for line in inspect.getsource(summary_coroutine).splitlines())
    assert ops[0] == "RETURN_GENERATOR" and ops.count("GET_AWAITABLE") == ops.count("YIELD_VALUE") == awaits
    console.print(
        f"called = summary_coroutine(42, desk) has returned. Sent = requests sent so far. The last send "
        f"raised StopIteration, value {anatomy_outcome[1]!r}. Bytecode (dis): "
        f"RETURN_GENERATOR first, so a call only makes the object; {awaits} awaits, {ops.count('YIELD_VALUE')} "
        "YIELD_VALUE instructions."
    )

    yield_kinds = {
        "cached": "cached_lookup(42)",
        "settled": "a settled future",
        "sleep0": "asyncio.sleep(0)",
    }
    model_orders = {kind: model_yield_order(kind) for kind in yield_kinds}
    real_orders = {kind: asyncio.run(real_yield_order(kind)) for kind in yield_kinds}
    for kind in ("cached", "settled"):
        assert model_orders[kind] == (["A1", "A2", "A3", "B1", "B2", "B3"], 0)
    assert model_orders["sleep0"] == (["A1", "B1", "A2", "B2", "A3", "B3"], 3)
    for kind in yield_kinds:
        assert real_orders[kind] == model_orders[kind][0], f"real asyncio ordered {kind} differently"
    yields = Table(title="Does an await give B a turn? A and B each await 3 times")
    yields.add_column("What A and B await", width=17)
    yields.add_column("A gave up the worker", justify="right", width=6)
    yields.add_column("Model order", width=17)
    yields.add_column("Real asyncio", width=17)
    yields.add_column("B ran inside A", justify="right", width=6)
    for kind, label in yield_kinds.items():
        order, suspensions = model_orders[kind]
        yields.add_row(label, str(suspensions), " ".join(order), " ".join(real_orders[kind]),
                       str(b_turns_inside_a(order)))
    console.print(yields)
    console.print("A gave up the worker = times A's task suspended (model count). B ran inside A = B's steps between A1 and A3.")

    model_block = {blocking: model_blocking(blocking) for blocking in (True, False)}
    real_block = {blocking: asyncio.run(real_blocking(blocking)) for blocking in (True, False)}
    assert model_block[True] == (0, BLOCK_MS, BLOCK_MS)
    assert model_block[False] == (BLOCK_MS, 0, 0)
    assert real_block[True] == 0 and real_block[False] >= 1
    blocking_table = Table(title="A waits; heartbeat task B ticks")
    blocking_table.add_column("How A waits", width=22)
    blocking_table.add_column("Model: B ticks in A's wait", justify="right", width=12)
    blocking_table.add_column("Model: first tick (ms)", justify="right", width=11)
    blocking_table.add_column("Model: most late (ms)", justify="right", width=10)
    blocking_table.add_column("Real: B ticks in A's wait", justify="right", width=12)
    for blocking, label in ((True, "blocking, time.sleep"), (False, "await asyncio.sleep")):
        during, first, late = model_block[blocking]
        real = str(real_block[blocking]) if blocking else "1 or more"
        blocking_table.add_row(label, str(during), str(first), str(late), real)
    console.print(blocking_table)
    console.print(
        f"Model: A waits {BLOCK_MS} ms; B ticks every 1 ms, {HEARTBEATS} times. Real: A waits "
        f"{int(REAL_WAIT_S * 1000)} ms; B ticks {REAL_HEARTBEATS} times with sleep(0). Only 0 vs 1 or more "
        "is guaranteed in the real run."
    )

    probe_rows, created_state, done_at_once = asyncio.run(start_probe())
    warned = never_awaited_warning()
    assert created_state == "CORO_CREATED"
    assert probe_rows == {
        "coro = job()": (False, False),
        "asyncio.create_task(job())": (False, True),
        "create_task, eager_task_factory": (True, True),
        "create_task(eager_start=True)": (True, True),
    }
    assert done_at_once, "an eager task that never suspends is already done when create_task returns"
    assert warned == ["RuntimeWarning: coroutine 'job' was never awaited"]
    yes_no = {True: "yes", False: "no"}
    starts = Table(title="Real asyncio: when does job()'s body start?")
    starts.add_column("How it is started", width=31)
    starts.add_column("Started before the call returned", width=15)
    starts.add_column("Started after one loop turn", width=13)
    for label, (before, after) in probe_rows.items():
        starts.add_row(label, yes_no[before], yes_no[after])
    console.print(starts)
    console.print(
        f"coro = job() left the object in {created_state}. With eager_task_factory, a task that never "
        f"suspends was done when create_task returned: {yes_no[done_at_once]}. Dropping a coroutine "
        f"object unawaited gave: {warned[0]}"
    )

    console.print(
        "\n[bold]Deterministic model.[/bold] Costs are invented inputs on a virtual clock; the scheduler, "
        "the dependencies, and the worker are simulated, and no asyncio is used in the model. The coroutine "
        "objects, frames, and bytecode are real. Not measured: real elapsed time, the cost of creating or "
        "switching tasks, or real dependencies."
    )
    console.print(
        f"[bold]Local observation ({platform.system()}, CPython {platform.python_version()}, "
        f"{asyncio.run(loop_name())}, this host's default asyncio loop).[/bold] The real asyncio rows "
        "record order only, never timing."
    )

    console.print("\n[bold yellow]Key Architect Insight[/bold yellow]")
    console.print(
        f"Callbacks, futures, and coroutines ran the same {len(reference.log)} logged steps and finished "
        f"{', '.join(map(str, order_ids))}. The syntax changed where the saved state lives "
        f"({counted['Callbacks'][0]} callback functions, or one coroutine frame), not the order of events."
    )
    console.print(
        f"An await gave up the worker only when something down its chain actually yielded: with a "
        f"never-suspending coroutine, B ran {b_turns_inside_a(model_orders['cached'][0])} times between A1 "
        f"and A3; with sleep(0), {b_turns_inside_a(model_orders['sleep0'][0])} times."
    )
    console.print(
        f"A blocking call inside async def held the only worker: B ticked {model_block[True][0]} times "
        f"during A's {BLOCK_MS} ms wait instead of {model_block[False][0]}."
    )


if __name__ == "__main__":
    main()
