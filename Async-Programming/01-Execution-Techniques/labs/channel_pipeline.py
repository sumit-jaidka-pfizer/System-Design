r"""Shared lists vs bounded channels: one three-stage orders pipeline.

Eight orders (41-47 and the missing 99) pass through intake -> enrich (the
standard step-A lookup: send 1 ms, wait 3 ms, check 1 ms) -> pack (2 ms per
item). The same pipeline runs twice on identical inputs: stages that share
plain lists and poll them, and stages joined by bounded channels. Then the
lab varies the channel capacity (0, 1, 2, 4, unbounded), fans enrich out to
two workers and back in, forgets a receiver, waits on two channels at once
(select), and spawns one task per order to show what a capacity does and does
not bound.

Both: a deterministic model (a generator-based scheduler on a virtual clock,
simulated orders store, no asyncio in the model) plus a local observation of
real asyncio.Queue and queue.Queue behavior on this host that checks ordering
and exceptions only, never timing.

Run from the workspace root on Windows:
    .\.venv\Scripts\python.exe .\Async-Programming\01-Execution-Techniques\labs\channel_pipeline.py
"""

import asyncio
import heapq
import platform
import queue
import threading
from collections import deque
from collections.abc import Generator
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from rich.console import Console
from rich.table import Table
from rich.text import Text

ORDERS = (41, 42, 43, 99, 44, 45, 46, 47)
ITEMS = {41: 1, 42: 2, 43: 3, 44: 1, 45: 2, 46: 3, 47: 1}  # order 99 is missing
INTAKE_MS = 1
SEND_MS, STORE_WAIT_MS, CHECK_MS = 1, 3, 1
PACK_MS_PER_ITEM = 2
CAPACITY = 2
SWEEP = (0, 1, 2, 4, None)
POLL_MS = 1
STOP_AFTER = 3
BIG_BATCH = 200
HARD_CAP_MS = 5000
SPIN_CAP_MS = 200
SELECT_RESULTS = 4
SELECT_HANDLE_MS = 3
SELECT_STOP_AT_MS = 2

RUN, WAIT, POLL, SENDING, RECEIVING, IDLE = "#", ".", "?", ">", "<", " "
MARKS = {"run": RUN, "wait": WAIT, "poll": POLL}

type Command = tuple[Any, ...]
type Proc = Generator[Command, Any, Any]


class ChannelClosed(Exception):
    pass


@dataclass
class Channel:
    """A FIFO channel. capacity=None is unbounded; capacity=0 is a rendezvous."""

    name: str
    capacity: int | None
    buffer: deque[Any] = field(default_factory=deque)
    waiting_senders: deque[tuple["Task", Any]] = field(default_factory=deque)
    waiting_receivers: deque["Task"] = field(default_factory=deque)
    closed: bool = False
    max_buffered: int = 0
    passed: int = 0  # messages a receiver has taken
    area: int = 0  # occupancy summed over every ms (message-ms), kept by the scheduler
    sojourn: int = 0  # sum over messages of (leave time - enter time); a hand-over adds 0
    clock: Any = None  # returns the scheduler's current ms
    entered: deque[int] = field(default_factory=deque)

    def has_room(self) -> bool:
        return self.capacity is None or len(self.buffer) < self.capacity

    def push(self, msg: Any) -> None:
        self.buffer.append(msg)
        self.entered.append(self.clock())
        assert self.capacity is None or len(self.buffer) <= self.capacity, f"{self.name} overflowed"
        self.max_buffered = max(self.max_buffered, len(self.buffer))

    def pop(self) -> Any:
        self.passed += 1
        self.sojourn += self.clock() - self.entered.popleft()
        return self.buffer.popleft()


@dataclass
class Task:
    name: str
    gen: Proc
    state: str = "ready"
    mark: str = IDLE
    waiting_on: str = ""
    selecting: list[Channel] | None = None
    trace: str = ""
    done_at: int = -1
    error: str = ""

    def count(self, mark: str) -> int:
        return self.trace.count(mark)


class Scheduler:
    """Runs generator tasks on a virtual clock.

    Rules: every task has its own worker. Timers due at the same ms wake in
    the order they were set; a task woken by a channel joins the back of the
    ready queue (FIFO). Waiting senders and receivers are served first come, first
    served. When nothing is ready and no timer is pending, any task that is
    not done is stuck for good: the scheduler reports a deadlock.
    """

    def __init__(self, cap_ms: int = HARD_CAP_MS) -> None:
        self.now = 0
        self.tasks: list[Task] = []
        self.channels: list[Channel] = []
        self.ready: deque[tuple[Task, Any, BaseException | None]] = deque()
        self.timers: list[tuple[int, int, Task]] = []
        self.seq = 0
        self.cap_ms = cap_ms
        self.deadlock: list[str] = []
        self.hit_cap = False
        self.peak_buffered = 0
        self.peak_senders_waiting = 0
        self.peak_held = 0
        self.peak_tasks = 0

    def channel(self, name: str, capacity: int | None) -> Channel:
        ch = Channel(name, capacity, clock=lambda: self.now)
        self.channels.append(ch)
        return ch

    def spawn(self, name: str, gen: Proc) -> Task:
        task = Task(name, gen)
        self.tasks.append(task)
        self.ready.append((task, None, None))
        return task

    def run(self) -> "Scheduler":
        while True:
            while self.ready:
                self._step(*self.ready.popleft())
            buffered = sum(len(ch.buffer) for ch in self.channels)
            senders = sum(t.state == "send" for t in self.tasks)
            self.peak_buffered = max(self.peak_buffered, buffered)
            self.peak_senders_waiting = max(self.peak_senders_waiting, senders)
            self.peak_held = max(self.peak_held, buffered + senders)
            self.peak_tasks = max(self.peak_tasks, sum(t.state != "done" for t in self.tasks))
            if not self.timers:
                self.deadlock = [f"{t.name} {t.waiting_on}" for t in self.tasks if t.state != "done"]
                return self
            due = self.timers[0][0]
            if due > self.cap_ms:
                due, self.hit_cap = self.cap_ms, True
            for task in self.tasks:
                task.trace += task.mark * (due - self.now)
            for ch in self.channels:
                ch.area += len(ch.buffer) * (due - self.now)
            self.now = due
            if self.hit_cap:
                return self
            while self.timers and self.timers[0][0] == due:
                self.ready.append((heapq.heappop(self.timers)[2], None, None))

    def _wake(self, task: Task, value: Any = None, error: BaseException | None = None) -> None:
        task.state, task.waiting_on = "ready", ""
        self.ready.append((task, value, error))

    def _deliver(self, ch: Channel, receiver: Task, ok: bool, msg: Any) -> None:
        if receiver.selecting is not None:
            index = receiver.selecting.index(ch)
            for other in receiver.selecting:
                if other is not ch:
                    other.waiting_receivers.remove(receiver)
            receiver.selecting = None
            self._wake(receiver, (index, ok, msg))
        else:
            self._wake(receiver, (ok, msg))

    def _take(self, ch: Channel) -> tuple[bool, Any] | None:
        """Receive without waiting: (True, msg), (False, None) if closed and empty, or None."""
        if ch.buffer:
            msg = ch.pop()
            if ch.waiting_senders:
                sender, waiting_msg = ch.waiting_senders.popleft()
                ch.push(waiting_msg)
                self._wake(sender)
            return True, msg
        if ch.waiting_senders:
            sender, msg = ch.waiting_senders.popleft()
            ch.passed += 1
            self._wake(sender)
            return True, msg
        return (False, None) if ch.closed else None

    def _step(self, task: Task, value: Any, error: BaseException | None) -> None:
        while True:
            try:
                cmd = task.gen.throw(error) if error else task.gen.send(value)
            except StopIteration:
                task.state, task.mark, task.done_at = "done", IDLE, self.now
                return
            except ChannelClosed as exc:
                task.state, task.mark, task.done_at, task.error = "done", IDLE, self.now, str(exc)
                return
            value, error = None, None
            match cmd:
                case ("run" | "wait" | "poll") as op, *rest:
                    ms = rest[0] if rest else POLL_MS
                    assert ms > 0
                    task.state, task.mark = "sleep", MARKS[op]
                    heapq.heappush(self.timers, (self.now + ms, self.seq, task))
                    self.seq += 1
                    return
                case ("send", ch, msg):
                    if ch.closed:
                        error = ChannelClosed(f"send on closed channel {ch.name}")
                    elif ch.waiting_receivers:
                        ch.passed += 1
                        self._deliver(ch, ch.waiting_receivers.popleft(), True, msg)
                    elif ch.has_room():
                        ch.push(msg)
                    else:
                        ch.waiting_senders.append((task, msg))
                        task.state, task.mark, task.waiting_on = "send", SENDING, f"waits to send on {ch.name}"
                        return
                case ("recv", ch):
                    value = self._take(ch)
                    if value is None:
                        ch.waiting_receivers.append(task)
                        task.state, task.mark, task.waiting_on = "recv", RECEIVING, f"waits to receive on {ch.name}"
                        return
                case ("select", chans):
                    for index, ch in enumerate(chans):
                        got = self._take(ch)
                        if got is not None:
                            value = (index, *got)
                            break
                    else:
                        for ch in chans:
                            ch.waiting_receivers.append(task)
                        task.selecting = list(chans)
                        task.state, task.mark = "recv", RECEIVING
                        task.waiting_on = "waits in select on " + ", ".join(ch.name for ch in chans)
                        return
                case ("close", ch):
                    if ch.closed:
                        error = ChannelClosed(f"close of closed channel {ch.name}")
                        continue
                    ch.closed = True
                    for receiver in list(ch.waiting_receivers):
                        self._deliver(ch, receiver, False, None)
                    ch.waiting_receivers.clear()
                    for sender, _ in ch.waiting_senders:
                        self._wake(sender, error=ChannelClosed(f"send on closed channel {ch.name}"))
                    ch.waiting_senders.clear()
                case _:
                    raise AssertionError(f"unknown command {cmd!r}")


# ---------------------------------------------------------------- the stages


def lookup(order: int) -> Generator[Command, Any, tuple[str, Any]]:
    """Standard step A: send 1 ms, wait for the orders store 3 ms, check 1 ms."""
    yield ("run", SEND_MS)
    yield ("wait", STORE_WAIT_MS)
    yield ("run", CHECK_MS)
    return ("ok", ITEMS[order]) if order in ITEMS else ("error", f"order {order} not found")


def packed(sched: Scheduler, done: list, order: int, outcome: tuple[str, Any]) -> Proc:
    kind, value = outcome
    if kind == "ok":
        yield ("run", PACK_MS_PER_ITEM * value)
        done.append((order, f"packed {value}", sched.now))
    else:
        done.append((order, value, sched.now))


def intake(orders: tuple[int, ...], out: Channel) -> Proc:
    for order in orders:
        yield ("run", INTAKE_MS)
        yield ("send", out, order)
    yield ("close", out)  # only the sender closes


def enrich(inp: Channel, out: Channel, stop_after: int | None = None) -> Proc:
    handled = 0
    while True:
        ok, order = yield ("recv", inp)
        if not ok:
            break
        outcome = yield from lookup(order)
        yield ("send", out, (order, outcome))
        handled += 1
        if handled == stop_after:
            return  # the bug: stops receiving and never closes its output
    yield ("close", out)


def enrich_worker(inp: Channel, out: Channel, still_sending: list[int], close_when_last: bool) -> Proc:
    while True:
        ok, order = yield ("recv", inp)
        if not ok:
            break
        outcome = yield from lookup(order)
        yield ("send", out, (order, outcome))
    still_sending[0] -= 1
    if close_when_last:
        if still_sending[0] == 0:
            yield ("close", out)
    else:
        yield ("close", out)  # the bug: the first sender to finish closes it


def pack(sched: Scheduler, inp: Channel, done: list) -> Proc:
    while True:
        ok, msg = yield ("recv", inp)
        if not ok:
            return
        yield from packed(sched, done, *msg)


@dataclass
class Flags:
    intake_done: bool = False
    enrich_done: bool = False


def intake_shared(orders: tuple[int, ...], to_enrich: Channel, flags: Flags) -> Proc:
    for order in orders:
        yield ("run", INTAKE_MS)
        to_enrich.push(order)  # unwritten rule: nobody else appends here
    flags.intake_done = True  # unwritten rule: set only after the last append


def enrich_shared(to_enrich: Channel, to_pack: Channel, flags: Flags, stop_after: int | None = None) -> Proc:
    handled = 0
    while True:
        if to_enrich.buffer:  # unwritten rule: check the list before the flag
            order = to_enrich.pop()
        elif flags.intake_done:
            break
        else:
            yield ("poll",)
            continue
        outcome = yield from lookup(order)
        to_pack.push((order, outcome))
        handled += 1
        if handled == stop_after:
            return  # the same bug: stops early and never sets its flag
    flags.enrich_done = True


def pack_shared(sched: Scheduler, to_pack: Channel, flags: Flags, done: list) -> Proc:
    while True:
        if to_pack.buffer:
            yield from packed(sched, done, *to_pack.pop())
        elif flags.enrich_done:
            return
        else:
            yield ("poll",)


# ---------------------------------------------------------------- the runs


@dataclass
class Result:
    label: str
    sched: Scheduler
    done: list
    chans: list[Channel]

    @property
    def batch_ms(self) -> int:
        return max(t for _, _, t in self.done)

    def task(self, name: str) -> Task:
        return next(t for t in self.sched.tasks if t.name == name)

    def send_wait(self, *names: str) -> int:
        return sum(self.task(n).count(SENDING) for n in names)

    @property
    def polls(self) -> int:
        return sum(t.count(POLL) for t in self.sched.tasks)


def shared_pipeline(orders: tuple[int, ...] = ORDERS, stop_after: int | None = None) -> Result:
    sched, done, flags = Scheduler(SPIN_CAP_MS if stop_after else HARD_CAP_MS), [], Flags()
    a, b = sched.channel("list 1", None), sched.channel("list 2", None)
    sched.spawn("intake", intake_shared(orders, a, flags))
    sched.spawn("enrich", enrich_shared(a, b, flags, stop_after))
    sched.spawn("pack", pack_shared(sched, b, flags, done))
    return Result("Shared lists", sched.run(), done, [a, b])


def channel_pipeline(capacity: int | None, orders: tuple[int, ...] = ORDERS, stop_after: int | None = None) -> Result:
    sched, done = Scheduler(), []
    a, b = sched.channel("ch1", capacity), sched.channel("ch2", capacity)
    sched.spawn("intake", intake(orders, a))
    sched.spawn("enrich", enrich(a, b, stop_after))
    sched.spawn("pack", pack(sched, b, done))
    return Result(f"Channels, capacity {capacity}", sched.run(), done, [a, b])


def fan_pipeline(close_when_last: bool) -> Result:
    sched, done, still_sending = Scheduler(), [], [2]
    a, b = sched.channel("ch1", CAPACITY), sched.channel("ch2", CAPACITY)
    sched.spawn("intake", intake(ORDERS, a))
    sched.spawn("enrich 1", enrich_worker(a, b, still_sending, close_when_last))
    sched.spawn("enrich 2", enrich_worker(a, b, still_sending, close_when_last))
    sched.spawn("pack", pack(sched, b, done))
    return Result("fixed" if close_when_last else "bug", sched.run(), done, [a, b])


def one_order_sender(order: int, out: Channel, still_sending: list[int]) -> Proc:
    yield ("run", INTAKE_MS)
    yield ("send", out, order)
    still_sending[0] -= 1
    if still_sending[0] == 0:
        yield ("close", out)  # the last sender closes


def task_per_order(capacity: int | None, orders: tuple[int, ...]) -> Result:
    sched, done, still_sending = Scheduler(), [], [len(orders)]
    a, b = sched.channel("ch1", capacity), sched.channel("ch2", capacity)
    for order in orders:
        sched.spawn(f"send {order}", one_order_sender(order, a, still_sending))
    sched.spawn("enrich", enrich(a, b))
    sched.spawn("pack", pack(sched, b, done))
    return Result(f"Task per order, capacity {capacity}", sched.run(), done, [a, b])


def select_run(cases: tuple[str, str]) -> tuple[list[str], int]:
    sched = Scheduler()
    chans = {"results": sched.channel("results", SELECT_RESULTS), "stop": sched.channel("stop", 1)}
    taken: list[str] = []

    def packer() -> Proc:
        for n in range(1, SELECT_RESULTS + 1):
            yield ("run", 1)
            yield ("send", chans["results"], f"r{n}")

    def supervisor() -> Proc:
        yield ("run", SELECT_STOP_AT_MS)
        yield ("send", chans["stop"], "stop")

    def collector() -> Proc:
        while True:
            index, ok, msg = yield ("select", [chans[c] for c in cases])
            taken.append(f"{msg}@{sched.now}")
            if cases[index] == "stop":
                return
            yield ("run", SELECT_HANDLE_MS)

    sched.spawn("packer", packer())
    sched.spawn("supervisor", supervisor())
    sched.spawn("collector", collector())
    sched.run()
    assert not sched.deadlock and all(t.state == "done" for t in sched.tasks)
    return taken, len(chans["results"].buffer)


async def real_bounded_queue() -> tuple[list[str], int]:
    """The note's snippet: a real asyncio.Queue(maxsize=2) between two tasks."""
    q: asyncio.Queue[int] = asyncio.Queue(maxsize=CAPACITY)
    log: list[str] = []
    most = 0

    async def producer() -> None:
        nonlocal most
        for order in (41, 42, 43):
            log.append(f"put {order}")
            await q.put(order)
            most = max(most, q.qsize())
            log.append(f"put {order} done")
        q.shutdown()  # close: later puts raise, gets drain the rest
        log.append("shutdown")

    async def consumer() -> None:
        while True:
            try:
                order = await q.get()
            except asyncio.QueueShutDown:
                log.append("closed")
                return
            log.append(f"got {order}")

    producing = asyncio.create_task(producer())
    consuming = asyncio.create_task(consumer())
    await producing
    await consuming
    try:
        q.put_nowait(44)
        log.append("put after shutdown accepted")
    except asyncio.QueueShutDown:
        log.append("put after shutdown raised")
    return log, most


def real_checks() -> dict[str, bool]:
    checks: dict[str, bool] = {}
    checks["asyncio.Queue(maxsize=0) is unbounded"] = asyncio.Queue(maxsize=0).maxsize == 0 and not asyncio.Queue().full()
    q0: asyncio.Queue[int] = asyncio.Queue(maxsize=0)
    for n in range(BIG_BATCH):
        q0.put_nowait(n)
    checks["asyncio.Queue(maxsize=0) is unbounded"] &= q0.qsize() == BIG_BATCH
    qi: asyncio.Queue[int] = asyncio.Queue(maxsize=3)
    qi.put_nowait(41)
    qi.put_nowait(42)
    qi.shutdown(immediate=True)
    try:
        qi.get_nowait()
        checks["shutdown(immediate=True) discards the buffer"] = False
    except asyncio.QueueShutDown:
        checks["shutdown(immediate=True) discards the buffer"] = qi.qsize() == 0
    qi.shutdown()
    checks["asyncio.Queue: a second shutdown() raises nothing"] = True
    tq: queue.Queue[int] = queue.Queue(maxsize=1)
    tq.put_nowait(41)
    try:
        tq.put_nowait(42)
        checks["queue.Queue full: put_nowait raises Full"] = False
    except queue.Full:
        checks["queue.Queue full: put_nowait raises Full"] = True
    tq.shutdown()
    drained = tq.get_nowait() == 41
    try:
        tq.get_nowait()
    except queue.ShutDown:
        checks["queue.Queue.shutdown(): drain, then ShutDown"] = drained
    tq.shutdown()
    checks["queue.Queue: a second shutdown() raises nothing"] = True
    checks["queue.Queue(maxsize=2), two threads: blocking put/get keep order"] = threaded_queue_order()
    return checks


def threaded_queue_order() -> bool:
    """Blocking put/get between two real threads; checks final order and bound only, never timing."""
    tq: queue.Queue[int] = queue.Queue(maxsize=CAPACITY)
    got: list[int] = []
    sizes: list[int] = []

    def producer() -> None:
        for order in (41, 42, 43, 44):
            tq.put(order)  # blocks while full
            sizes.append(tq.qsize())
        tq.shutdown()

    def consumer() -> None:
        while True:
            try:
                got.append(tq.get())  # blocks while empty
            except queue.ShutDown:
                return

    threads = [threading.Thread(target=producer), threading.Thread(target=consumer)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)
    return not any(t.is_alive() for t in threads) and got == [41, 42, 43, 44] and max(sizes) <= CAPACITY


# ---------------------------------------------------------------- checks


def check_pipeline(r: Result, capacity: int | None) -> None:
    assert not r.sched.deadlock and not r.sched.hit_cap, (r.label, r.sched.deadlock)
    assert all(t.state == "done" and not t.error for t in r.sched.tasks)
    assert [o for o, _, _ in r.done] == list(ORDERS), "every order once, in input order"
    assert len({o for o, _, _ in r.done}) == len(ORDERS)
    for ch in r.chans:
        assert not ch.buffer and ch.passed == len(ORDERS)
        if capacity is not None:
            assert ch.max_buffered <= capacity
        # Little's Law over a window that starts and ends empty, from two separate measurements:
        # L = time average of occupancy (area / window); W = mean of each message's leave - enter.
        window = Fraction(r.batch_ms)
        lam, w, l = ch.passed / window, Fraction(ch.sojourn, ch.passed), ch.area / window
        assert l == lam * w, (ch.name, l, lam * w)
    for task in r.sched.tasks:
        assert len(task.trace) == r.sched.now
    busy = sum(PACK_MS_PER_ITEM * ITEMS.get(o, 0) for o in ORDERS)
    assert r.task("pack").count(RUN) == busy
    assert r.task("intake").count(RUN) == INTAKE_MS * len(ORDERS)


def trace_table(title: str, results: list[Result]) -> Table:
    longest = max(r.sched.now for r in results)
    table = Table(title=title)
    table.add_column("Design", width=8)
    table.add_column("Task", width=6)
    table.add_column("".join(f"{ms:<5}" for ms in range(0, longest, 5)) + " ms", no_wrap=True)
    table.add_column("Done", justify="right", width=4)
    for r in results:
        for n, task in enumerate(r.sched.tasks):
            table.add_row(
                r.label if n == 0 else "", task.name, Text(task.trace), str(task.done_at),
                end_section=n == len(r.sched.tasks) - 1,
            )
    return table


def check_scheduler_rules() -> None:
    """The rules the note states: woken tasks go to the back; senders FIFO; one close."""
    expected = {
        0: ["a sent", "bystander", "got a", "got b", "got c", "got d", "b sent", "c sent", "d sent"],
        1: ["a sent", "bystander", "b sent", "got a", "got b", "got c", "got d", "c sent", "d sent"],
    }
    for capacity, want in expected.items():
        sched, log = Scheduler(), []
        ch = sched.channel("rule", capacity)

        def receiver() -> Proc:
            for _ in range(4):
                ok, msg = yield ("recv", ch)
                log.append(f"got {msg}")

        def sender(name: str) -> Proc:
            yield ("send", ch, name)
            log.append(f"{name} sent")

        def bystander() -> Proc:
            log.append("bystander")
            yield from ()

        sched.spawn("receiver", receiver())
        sched.spawn("a", sender("a"))
        sched.spawn("bystander", bystander())
        for name in "bcd":
            sched.spawn(name, sender(name))
        sched.run()
        assert log == want, (capacity, log)

    def closes_twice(ch: Channel) -> Proc:
        yield ("close", ch)
        yield ("close", ch)

    sched = Scheduler()
    twice = sched.spawn("closer", closes_twice(sched.channel("twice", 1)))
    sched.run()
    assert twice.error == "close of closed channel twice", twice.error

    # Waiting receivers are served FIFO; close wakes the rest FIFO with "closed".
    sched, log = Scheduler(), []
    ch = sched.channel("recv rule", 1)

    def waiting_receiver(name: str) -> Proc:
        ok, msg = yield ("recv", ch)
        log.append(f"{name} got {msg}" if ok else f"{name} closed")

    def sends_then_closes() -> Proc:
        yield ("send", ch, "x")
        yield ("send", ch, "y")
        yield ("close", ch)

    for name in ("r1", "r2", "r3", "r4"):
        sched.spawn(name, waiting_receiver(name))
    sched.spawn("sender", sends_then_closes())
    sched.run()
    assert log == ["r1 got x", "r2 got y", "r3 closed", "r4 closed"], log

    # Close wakes every waiting sender, FIFO, with "send on closed channel".
    sched, log = Scheduler(), []
    ch = sched.channel("send rule", 0)

    def blocked_sender(name: str) -> Proc:
        try:
            yield ("send", ch, name)
            log.append(f"{name} sent")
        except ChannelClosed as exc:
            log.append(f"{name}: {exc}")

    def closer() -> Proc:
        yield ("close", ch)

    for name in ("s1", "s2", "s3"):
        sched.spawn(name, blocked_sender(name))
    sched.spawn("closer", closer())
    sched.run()
    assert not sched.deadlock and log == [f"{n}: send on closed channel send rule" for n in ("s1", "s2", "s3")], log


def main() -> None:
    check_scheduler_rules()
    console = Console()
    pack_costs = ", ".join(f"{o}: {PACK_MS_PER_ITEM * ITEMS[o]}" for o in ORDERS if o in ITEMS)
    console.print("[bold]One orders pipeline, shared lists vs bounded channels (virtual ms)[/bold]")
    console.print(
        f"{len(ORDERS)} orders in this order: {' '.join(map(str, ORDERS))}. Intake {INTAKE_MS} ms each. "
        f"Enrich = lookup: send {SEND_MS}, wait {STORE_WAIT_MS}, check {CHECK_MS} (99 is not found). "
        f"Pack {PACK_MS_PER_ITEM} ms per item ({pack_costs}; 99 skips packing). "
        "Each stage task has its own worker."
    )
    console.print(
        f"[bold]Predict first:[/bold] with a bounded channel of capacity {CAPACITY} between stages, when "
        "does intake first wait, and does the batch finish later than with shared lists that never make "
        "intake wait? Which capacity, 0 to 4, finishes the batch soonest?\n"
    )

    # Part 1: same pipeline, two designs.
    shared = shared_pipeline()
    bounded = channel_pipeline(CAPACITY)
    shared.label, bounded.label = "Shared", f"Chan {CAPACITY}"
    check_pipeline(shared, None)
    check_pipeline(bounded, CAPACITY)
    assert [(o, s) for o, s, _ in shared.done] == [(o, s) for o, s, _ in bounded.done]
    assert shared.send_wait("intake", "enrich") == 0 and bounded.send_wait("intake") > 0
    assert shared.polls > 0 and bounded.polls == 0
    assert shared.chans[0].max_buffered > CAPACITY
    first_wait = bounded.task("intake").trace.index(SENDING)
    poll_delay = shared.batch_ms - bounded.batch_ms
    assert 0 < poll_delay <= POLL_MS, "a poll finds new work at most one poll interval late"
    shared_at = {o: t for o, _, t in shared.done}
    bounded_at = {o: t for o, _, t in bounded.done}
    late = [o for o in ORDERS if shared_at[o] > bounded_at[o]]
    assert all(shared_at[o] - bounded_at[o] == POLL_MS for o in late)
    found_late = [o for i, o in enumerate(ORDERS) if o in late and (i == 0 or ORDERS[i - 1] not in late)]
    assert len(found_late) == 2
    first_late, last_late = found_late
    after_first = ORDERS[ORDERS.index(first_late) + 1:]
    caught_up = next(o for o in after_first if o not in late)
    assert caught_up == 44 and shared_at[44] == bounded_at[44]
    assert last_late == 46 and shared_at[46] - bounded_at[46] == POLL_MS
    assert shared_at[ORDERS[-1]] - bounded_at[ORDERS[-1]] == poll_delay

    console.print("1. Same orders, same stages, two ways to hand work on")
    console.print(
        "Key: # running, . waiting for the orders store, ? polled a shared list and found it empty, "
        "> waiting to send (channel full), < waiting to receive (channel empty), blank = done."
    )
    console.print(trace_table("Traces", [shared, bounded]))
    main_table = Table(title="Queue bound and backpressure")
    for col, w in (("Design", 13), ("Done", 4), ("Max in 1", 6), ("Max in 2", 6), ("Intake waited", 7),
                   ("Wasted polls", 6), ("Batch ms", 5)):
        main_table.add_column(col, justify="left" if col == "Design" else "right", width=w)
    for r, label in ((shared, "Shared lists"), (bounded, f"Channels, {CAPACITY}")):
        main_table.add_row(label, str(len(r.done)), str(r.chans[0].max_buffered), str(r.chans[1].max_buffered),
                           str(r.send_wait("intake")), str(r.polls), str(r.batch_ms))
    console.print(main_table)
    console.print(
        f"Both completed {' '.join(str(o) for o, _, _ in bounded.done)} in that order (99: "
        f"{dict((o, s) for o, s, _ in bounded.done)[99]}). Intake first waited at {first_wait} ms. "
        "Max in 1 / 2 = most orders sitting between intake and enrich / enrich and pack. "
        f"Shared lists finished {poll_delay} ms later. Pack found orders {first_late} and {last_late} one "
        "poll late: each reached list 2 in the same ms as a poll, just after it. "
        f"Late done times: {', '.join(f'{o} ({shared_at[o]} vs {bounded_at[o]})' for o in late)}. "
        f"Order {first_late}'s delay was absorbed ({caught_up} finished at {bounded_at[caught_up]} ms in "
        f"both); only order {last_late}'s delay reached the end of the batch."
    )

    # Part 2: capacity sweep.
    sweep = {cap: channel_pipeline(cap) for cap in SWEEP}
    for cap, r in sweep.items():
        check_pipeline(r, cap)
    assert sweep[0].chans[0].max_buffered == sweep[0].chans[1].max_buffered == 0
    assert all(sweep[c].send_wait("intake") >= sweep[d].send_wait("intake") for c, d in ((0, 1), (1, 2), (2, 4)))
    assert sweep[None].send_wait("intake", "enrich") == 0
    best = min(r.batch_ms for r in sweep.values())
    assert sweep[0].batch_ms > best and sweep[0].send_wait("enrich") > 0
    assert sweep[None].chans[0].max_buffered > sweep[4].chans[0].max_buffered
    console.print("\n2. Change only the capacity of both channels")
    sweep_table = Table(title="Capacity sweep (0 = rendezvous)")
    for col, w in (("Capacity", 9), ("Max in 1", 6), ("Max in 2", 6), ("Intake waited", 7),
                   ("Enrich waited", 7), ("Batch ms", 5), ("L in 1", 6), ("W in 1 ms", 6)):
        sweep_table.add_column(col, justify="right", width=w)
    for cap, r in sweep.items():
        ch = r.chans[0]
        l_measured, w_measured = Fraction(ch.area, r.batch_ms), Fraction(ch.sojourn, ch.passed)
        assert l_measured == Fraction(ch.passed, r.batch_ms) * w_measured
        sweep_table.add_row("unbounded" if cap is None else str(cap), str(ch.max_buffered),
                            str(r.chans[1].max_buffered), str(r.send_wait("intake")), str(r.send_wait("enrich")),
                            str(r.batch_ms), f"{float(l_measured):.2f}", f"{float(w_measured):.2f}")
    console.print(sweep_table)
    unb = sweep[None].chans[0]
    console.print(
        f"Little's Law, channel 1, unbounded, two separate measurements: L = occupancy summed per ms / "
        f"window = {unb.area} order-ms / {sweep[None].batch_ms} ms = {unb.area / sweep[None].batch_ms:.2f} "
        f"orders; W = sum of (leave - enter) / orders = {unb.sojourn} / {unb.passed} = "
        f"{unb.sojourn / unb.passed:.2f} ms; lambda x W = ({unb.passed} / {sweep[None].batch_ms}) x "
        f"{unb.sojourn / unb.passed:.2f} = L, asserted with exact fractions. Enrich waited = ms enrich "
        "spent waiting to send to pack."
    )
    enrich0 = sweep[0].task("enrich").trace
    enrich0_waits = [ms for ms, mark in enumerate(enrich0) if mark == SENDING]
    cap0_extra = sweep[0].batch_ms - sweep[1].batch_ms
    assert cap0_extra == 1 < len(enrich0_waits) == 2
    console.print(
        f"Capacity 0: enrich waited to send at {' and '.join(map(str, enrich0_waits))} ms (pack busy); "
        f"only {cap0_extra} ms of those {len(enrich0_waits)} reaches the end of the batch."
    )

    # Part 3: growth with input size, and one task per order.
    big = tuple(1000 + n for n in range(BIG_BATCH))
    for n in big:
        ITEMS[n] = n % 3 + 1
    growth = [
        (len(ORDERS), "Shared lists, 1 producer", shared),
        (len(ORDERS), f"Channels {CAPACITY}, 1 producer", bounded),
        (BIG_BATCH, "Shared lists, 1 producer", shared_pipeline(big)),
        (BIG_BATCH, f"Channels {CAPACITY}, 1 producer", channel_pipeline(CAPACITY, big)),
        (BIG_BATCH, "Unbounded, task per order", task_per_order(None, big)),
        (BIG_BATCH, f"Channels {CAPACITY}, task per order", task_per_order(CAPACITY, big)),
    ]
    for size, _, r in growth:
        assert not r.sched.deadlock and len(r.done) == size
    g = [r for _, _, r in growth]
    assert g[2].sched.peak_held > g[0].sched.peak_held > g[1].sched.peak_held == g[3].sched.peak_held
    assert g[1].sched.peak_held <= 2 * CAPACITY + 1
    assert g[5].sched.peak_buffered <= 2 * CAPACITY and g[5].sched.peak_senders_waiting > BIG_BATCH // 2
    assert g[4].sched.peak_held == g[5].sched.peak_held > BIG_BATCH // 2
    assert g[5].sched.peak_tasks == BIG_BATCH + 2
    assert g[3].batch_ms == g[4].batch_ms == g[5].batch_ms, "200 sender tasks finish no sooner"
    console.print("\n3. Where the waiting orders sit as the input grows")
    grow_table = Table(title="Peak orders held between stages")
    for col, w in (("N", 3), ("Design", 26), ("Tasks", 5), ("In buffers", 7), ("Senders waiting", 7),
                   ("Held", 4), ("Batch ms", 5)):
        grow_table.add_column(col, justify="left" if col == "Design" else "right", width=w)
    for size, label, r in growth:
        s = r.sched
        grow_table.add_row(str(size), label, str(s.peak_tasks), str(s.peak_buffered), str(s.peak_senders_waiting),
                           str(s.peak_held), str(r.batch_ms), end_section=size == len(ORDERS) and "Channels" in label)
    console.print(grow_table)
    console.print("Held = orders in channel buffers or shared lists + orders inside senders that wait to send.")
    for n in big:
        del ITEMS[n]

    # Part 4: fan-out and fan-in.
    fixed, bug = fan_pipeline(True), fan_pipeline(False)
    assert not fixed.sched.deadlock and all(not t.error for t in fixed.sched.tasks)
    assert sorted(o for o, _, _ in fixed.done) == sorted(ORDERS)
    assert fixed.batch_ms < bounded.batch_ms
    bug_errors = [f"{t.name}: {t.error}" for t in bug.sched.tasks if t.error]
    assert any("send on closed channel ch2" in e for e in bug_errors)
    assert len(bug.done) < len(ORDERS)
    lost = sorted(set(ORDERS) - {o for o, _, _ in bug.done})
    console.print("\n4. Fan-out to two enrich workers, fan-in to one pack channel")
    fan_table = Table(title=f"Who closes ch2? (capacity {CAPACITY})")
    for col, w in (("Close rule", 22), ("Done", 4), ("Lost", 4), ("Batch ms", 5), ("Error", 26)):
        fan_table.add_column(col, justify="right" if col in ("Done", "Batch ms") else "left", width=w)
    fan_table.add_row("First sender to finish", str(len(bug.done)), " ".join(map(str, lost)), str(bug.batch_ms),
                      "; ".join(bug_errors))
    fan_table.add_row("Last sender (counter)", str(len(fixed.done)), "-", str(fixed.batch_ms), "none")
    console.print(fan_table)
    console.print(
        f"Fixed run: completion order {' '.join(str(o) for o, _, _ in fixed.done)}; pack ran "
        f"{fixed.task('pack').count(RUN)} of {fixed.batch_ms} ms, enrich workers "
        f"{fixed.task('enrich 1').count(RUN) + fixed.task('enrich 1').count(WAIT)} and "
        f"{fixed.task('enrich 2').count(RUN) + fixed.task('enrich 2').count(WAIT)} ms each."
    )

    # Part 5: a forgotten receiver.
    stuck = channel_pipeline(CAPACITY, stop_after=STOP_AFTER)
    spin = shared_pipeline(stop_after=STOP_AFTER)
    assert len(stuck.sched.deadlock) == 2 and not stuck.sched.hit_cap
    assert any("intake waits to send on ch1" == d for d in stuck.sched.deadlock)
    assert any("pack waits to receive on ch2" == d for d in stuck.sched.deadlock)
    assert len(stuck.done) == len(spin.done) == STOP_AFTER
    assert spin.sched.hit_cap and not spin.sched.deadlock and spin.task("pack").state != "done"
    stranded = len(spin.chans[0].buffer)
    assert stranded == len(ORDERS) - STOP_AFTER
    console.print(f"\n5. Enrich stops after {STOP_AFTER} orders without closing its output")
    stop_table = Table(title="A forgotten receiver, no locks anywhere")
    for col, w in (("Design", 13), ("Done", 4), ("Run ends", 23), ("What the scheduler sees", 27)):
        stop_table.add_column(col, justify="right" if col == "Done" else "left", width=w)
    stop_table.add_row(f"Channels, {CAPACITY}", str(len(stuck.done)),
                       f"deadlock found at {stuck.sched.now} ms", "; ".join(stuck.sched.deadlock))
    stop_table.add_row("Shared lists", str(len(spin.done)), f"still polling at {SPIN_CAP_MS} ms cap",
                       f"{spin.polls} wasted polls; {stranded} orders stranded; no error")
    console.print(stop_table)

    # Part 6: select.
    first, left_first = select_run(("results", "stop"))
    second, left_second = select_run(("stop", "results"))
    assert first[-1].startswith("stop") and len(first) == SELECT_RESULTS + 1 and left_first == 0
    assert second[-1].startswith("stop") and len(second) < len(first) and left_second > 0
    console.print("\n6. select: wait on two channels, take whichever is ready")
    console.print(
        f"A packer sends results r1-r{SELECT_RESULTS} at 1-{SELECT_RESULTS} ms; a supervisor sends stop at "
        f"{SELECT_STOP_AT_MS} ms. The collector selects, then spends {SELECT_HANDLE_MS} ms per result. "
        "Tie rule in this model: if both are ready, the case listed first wins."
    )
    select_table = Table(title="Same messages, two case orders")
    for col, w in (("Cases listed", 16), ("Taken (message@ms)", 30), ("Left unread", 6)):
        select_table.add_column(col, justify="right" if col == "Left unread" else "left", width=w)
    select_table.add_row("results, stop", " ".join(first), str(left_first))
    select_table.add_row("stop, results", " ".join(second), str(left_second))
    console.print(select_table)

    # Part 7: the real queues.
    log, most = asyncio.run(real_bounded_queue())
    assert log.index("put 43") < log.index("got 41") < log.index("put 43 done")
    assert log.index("got 42") < log.index("put 43 done"), "a woken putter does not keep the freed slot"
    assert log.index("shutdown") < log.index("got 43") < log.index("closed")
    assert log[-1] == "put after shutdown raised" and most <= CAPACITY
    checks = real_checks()
    assert all(checks.values()) and len(checks) == 7
    console.print("\n7. Real queues on this machine")
    console.print(f"asyncio.Queue(maxsize={CAPACITY}), producer then consumer task: " + ", ".join(log) + ".")
    for name, ok in checks.items():
        console.print(f"  {name}: {'yes' if ok else 'NO'}")

    console.print(
        "\n[bold]Deterministic model[/bold] for parts 1-6: invented costs on a virtual clock, every stage task "
        "on its own worker, channel operations and polls cost nothing. Not measured: real elapsed time, real "
        "threads or cores, memory per message, a real orders store, or what a poll costs."
    )
    console.print(
        f"[bold]Local observation (Windows, CPython {platform.python_version()})[/bold] for part 7: event "
        "order and exceptions of real queues, no timing."
    )
    console.print("\n[bold yellow]Key Architect Insight[/bold yellow]")
    console.print(
        f"Capacity {CAPACITY} kept at most {bounded.chans[0].max_buffered} orders in each channel "
        f"(shared list: {shared.chans[0].max_buffered}) and finished at {bounded.batch_ms} ms (shared lists: "
        f"{shared.batch_ms}): the extra orders only waited somewhere else. "
        f"Capacity 0 took {sweep[0].batch_ms} ms; a small buffer absorbs uneven stage times."
    )
    console.print(
        f"A bound on the channel is not a bound on the program: {BIG_BATCH} sender tasks held "
        f"{g[5].sched.peak_held} orders behind a capacity-{CAPACITY} channel. And a receiver that stops "
        "early turns backpressure into a deadlock, with no lock in sight."
    )


if __name__ == "__main__":
    main()
