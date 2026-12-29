"""A tiny event loop vs a blocking stepper, on one thread and a virtual clock.

Compares two ways for one thread to serve the standard order workload (order
summaries: lookup, stock check, shipping quote, build) for orders 41, 42, 43,
and 99:
  * a blocking stepper: each read keeps the thread until its reply is there;
  * a readiness loop: a ready queue, a timer queue, registered readers on
    simulated sockets, and handles that can be cancelled.
Then it shows cancelled handles being skipped, one long callback delaying
three ready ones, and 1,000 waits held by one loop thread (counted, not run).

Parts 1-4 are a deterministic model on a virtual clock (ms). Part 5 is a local
observation of real Python objects (a selector, socket pairs for read and write
readiness, an asyncio loop); it checks outcomes and order, never timing.

Run from the workspace root:
    .\\.venv\\Scripts\\python.exe .\\Async-Programming\\01-Execution-Techniques\\labs\\tiny_event_loop.py
"""

import asyncio
import heapq
import itertools
import platform
import selectors
import socket
import sys
import threading
from collections import Counter, deque
from collections.abc import Callable
from dataclasses import dataclass, field

from rich.console import Console
from rich.table import Table

# Standard order workload (virtual ms). Step: (dependency, wait after the send).
SEND_MS = 1
CHECK_MS = 1
BUILD_MS = 1
STEPS = {"A": ("orders store", 3), "B": ("stock service", 2), "C": ("shipping service", 4)}
ITEMS = {41: "1 item", 42: "2 items", 43: "3 items"}
MISSING = 99
ARRIVE_MS = {41: 0, 42: 1, 43: 2, 99: 3}

# Part 2: cancelled handles.
REMINDER_AFTER_MS = 10
HANG_UP_MS = 2

# Part 3: one long callback on the loop.
PLAN_MS = 10
CUT_SLICES = 10
REPLY_READY_MS = {41: 1, 42: 2, 43: 3}

# Part 4: many waits, one thread.
CONNECTIONS = 1_000
FIRST_MESSAGE_MS = 100
MESSAGES_PER_MS = 10

MAX_TURNS = 1_000

# Part 5: write readiness on a real socket pair (64 KiB sends, capped at 64 MiB).
WRITE_CHUNK = 65_536
MAX_WRITE_CHUNKS = 1_024
READY_WAIT_S = 10  # upper bound for a poll whose event has already happened


@dataclass(eq=False)
class Handle:
    """One scheduled callback: in the ready queue, the timer queue, or on a reader."""

    label: str
    fn: Callable[[], None]
    kind: str  # "soon", "timer", or "reader"
    created_turn: int
    when: int = 0  # timers: due time
    cancelled: bool = False
    ready_at: int | None = None  # when it became ready to run
    ran_at: int | None = None

    def cancel(self) -> None:
        self.cancelled = True


@dataclass(eq=False)
class Source:
    """A simulated non-blocking socket: a reply becomes readable at ready_at."""

    name: str
    ready_at: int | None = None
    data: str = ""

    def readable(self, now: int) -> bool:
        return self.ready_at is not None and self.ready_at <= now

    def recv(self, now: int) -> str:
        if not self.readable(now):
            raise BlockingIOError(f"{self.name}: nothing to read at {now} ms")
        data, self.ready_at, self.data = self.data, None, ""
        return data


@dataclass
class TurnRow:
    turn: int
    clock: int
    ready: int
    ran: list[str]
    timers: int
    readers: int


@dataclass
class TinyLoop:
    now: int = 0
    turn: int = 0
    ready: deque[Handle] = field(default_factory=deque)
    timers: list[tuple[int, int, Handle]] = field(default_factory=list)
    readers: dict[str, tuple[Source, Handle, int]] = field(default_factory=dict)
    rows: list[TurnRow] = field(default_factory=list)
    skipped: Counter[str] = field(default_factory=Counter)
    seq: itertools.count = field(default_factory=itertools.count)
    busy_ms: int = 0
    idle_ms: int = 0
    max_readers: int = 0
    max_ready: int = 0
    handles: list[Handle] = field(default_factory=list)

    def _new(self, label: str, fn: Callable[[], None], kind: str) -> Handle:
        handle = Handle(label, fn, kind, self.turn)
        self.handles.append(handle)
        return handle

    def call_soon(self, label: str, fn: Callable[[], None]) -> Handle:
        handle = self._new(label, fn, "soon")
        handle.ready_at = self.now
        self.ready.append(handle)
        return handle

    def call_at(self, when: int, label: str, fn: Callable[[], None]) -> Handle:
        assert when >= self.now, "a timer cannot be due in the past"
        handle = self._new(label, fn, "timer")
        handle.when = when
        heapq.heappush(self.timers, (when, next(self.seq), handle))
        return handle

    def call_later(self, delay: int, label: str, fn: Callable[[], None]) -> Handle:
        return self.call_at(self.now + delay, label, fn)

    def add_reader(self, source: Source, label: str, fn: Callable[[], None]) -> Handle:
        assert source.name not in self.readers, f"{source.name} already has a reader"
        handle = self._new(label, fn, "reader")
        self.readers[source.name] = (source, handle, next(self.seq))
        self.max_readers = max(self.max_readers, len(self.readers))
        return handle

    def remove_reader(self, source: Source) -> None:
        del self.readers[source.name]

    def run_cpu(self, ms: int) -> None:
        """A callback's own work: it keeps the one thread, so the clock moves."""
        self.now += ms
        self.busy_ms += ms

    def run_once(self) -> bool:
        """One loop turn. Returns False when there is nothing left to wait for."""
        self.turn += 1
        dropped = []
        # 1. Drop cancelled timers from the front of the timer queue.
        while self.timers and self.timers[0][2].cancelled:
            dropped.append("~" + heapq.heappop(self.timers)[2].label)
            self.skipped["timer"] += 1
        # 2. Poll timeout: 0 if callbacks are ready; else until the next timer or reply.
        if self.ready:
            target = self.now
        else:
            due = [self.timers[0][0]] if self.timers else []
            due += [src.ready_at for src, _, _ in self.readers.values() if src.ready_at is not None]
            if not due:
                if dropped:
                    self.rows.append(TurnRow(self.turn, self.now, 0, dropped, len(self.timers), len(self.readers)))
                else:
                    self.turn -= 1
                return False
            target = max(self.now, min(due))
        assert target >= self.now, "the clock never goes backward"
        self.idle_ms += target - self.now
        self.now = target
        # 3. I/O poll: every registered reader whose socket is readable.
        polled = sorted(self.readers.values(), key=lambda r: (r[0].ready_at or 0, r[2]))
        for src, handle, _ in polled:
            if not src.readable(self.now):
                continue
            if handle.cancelled:
                self.remove_reader(src)
                self.skipped["reader"] += 1
                dropped.append("~" + handle.label)
                continue
            assert handle not in self.ready, "a reader is queued at most once"
            handle.ready_at = src.ready_at
            self.ready.append(handle)
        # 4. Due timers join the ready queue, earliest first, ties by insertion.
        while self.timers and self.timers[0][0] <= self.now:
            handle = heapq.heappop(self.timers)[2]
            handle.ready_at = handle.when
            self.ready.append(handle)
        # 5. Run only the callbacks that are ready now; new ones wait a turn.
        clock, count, ran = self.now, len(self.ready), list(dropped)
        self.max_ready = max(self.max_ready, count)
        for _ in range(count):
            handle = self.ready.popleft()
            if handle.cancelled:
                self.skipped["ready"] += 1
                ran.append("~" + handle.label)
                continue
            assert handle.created_turn < self.turn, "scheduled this turn, runs next turn"
            assert handle.ready_at is not None and handle.ready_at <= self.now
            handle.ran_at = self.now
            ran.append(handle.label)
            handle.fn()
        self.rows.append(TurnRow(self.turn, clock, count, ran, len(self.timers), len(self.readers)))
        return True

    def run(self) -> None:
        while self.run_once():
            assert self.turn < MAX_TURNS, "the loop did not finish"
        assert not self.ready and not self.timers, "nothing may be left queued"
        assert not self.readers, "every reader was removed by its callback"


# ---------------------------------------------------------------- part 1


@dataclass
class Summary:
    order: int
    started: int | None = None
    done_at: int | None = None
    outcome: str = ""
    replies: dict[str, str] = field(default_factory=dict)


def reply_for(order: int, step: str) -> str:
    if step == "A":
        return "missing" if order == MISSING else ITEMS[order]
    return {"B": "in stock", "C": "quote ok"}[step]


def finish(summary: Summary, now: int, outcome: str) -> None:
    assert summary.done_at is None, "a summary completes exactly once"
    summary.done_at, summary.outcome = now, outcome


def summarise(summary: Summary) -> str:
    return f"{summary.replies['A']}, {summary.replies['B']}, {summary.replies['C']}"


def run_stepper(orders: tuple[int, ...]) -> tuple[dict[int, Summary], dict[str, int]]:
    """One thread; every read blocks until its reply is there; one order at a time."""
    now, busy, blocked, reads = 0, 0, 0, 0
    in_progress = most_in_progress = pending = most_pending = 0
    results = {}
    for order in sorted(orders, key=lambda o: ARRIVE_MS[o]):
        summary = results[order] = Summary(order)
        now = max(now, ARRIVE_MS[order])
        summary.started = now
        in_progress += 1
        most_in_progress = max(most_in_progress, in_progress)
        for step in "ABC":
            _, wait = STEPS[step]
            now, busy = now + SEND_MS, busy + SEND_MS
            sock = Source(f"{step}{order}", ready_at=now + wait, data=reply_for(order, step))
            pending += 1
            most_pending = max(most_pending, pending)
            blocked += sock.ready_at - now  # the blocking read keeps the thread
            now = sock.ready_at
            reads += 1
            summary.replies[step] = sock.recv(now)
            pending -= 1
            now, busy = now + CHECK_MS, busy + CHECK_MS
            if summary.replies[step] == "missing":
                finish(summary, now, f"error: order {order} not found")
                break
        else:
            now, busy = now + BUILD_MS, busy + BUILD_MS
            finish(summary, now, summarise(summary))
        in_progress -= 1
    stats = {
        "busy": busy, "blocked": blocked, "reads": reads,
        "in_progress": most_in_progress, "waits": most_pending,
    }
    return results, stats


def run_loop(orders: tuple[int, ...]) -> tuple[dict[int, Summary], TinyLoop, int]:
    loop = TinyLoop()
    results = {order: Summary(order) for order in orders}
    in_progress = 0
    most_in_progress = 0

    def send(order: int, step: str) -> None:
        _, wait = STEPS[step]
        loop.run_cpu(SEND_MS)
        sock = Source(f"{step}{order}", ready_at=loop.now + wait, data=reply_for(order, step))
        loop.add_reader(sock, f"{step}{order}", lambda: on_reply(order, step, sock))

    def start(order: int) -> None:
        nonlocal in_progress, most_in_progress
        results[order].started = loop.now
        in_progress += 1
        most_in_progress = max(most_in_progress, in_progress)
        send(order, "A")

    def done(order: int, outcome: str) -> None:
        nonlocal in_progress
        finish(results[order], loop.now, outcome)
        in_progress -= 1

    def on_reply(order: int, step: str, sock: Source) -> None:
        summary = results[order]
        summary.replies[step] = sock.recv(loop.now)
        loop.remove_reader(sock)
        loop.run_cpu(CHECK_MS)
        if step == "A":
            if summary.replies["A"] == "missing":
                done(order, f"error: order {order} not found")
                return
            send(order, "B")
            send(order, "C")
        elif "B" in summary.replies and "C" in summary.replies:
            loop.call_soon(f"D{order}", lambda: build(order))

    def build(order: int) -> None:
        loop.run_cpu(BUILD_MS)
        done(order, summarise(results[order]))

    for order in orders:
        loop.call_at(ARRIVE_MS[order], f"go{order}", lambda order=order: start(order))
    loop.run()
    return results, loop, most_in_progress


# ---------------------------------------------------------------- part 2


def run_cancellation() -> tuple[TinyLoop, dict[str, Handle], dict[int, Summary]]:
    """Lookups 42 and 43, each with a reminder timer; 43's customer hangs up."""
    loop = TinyLoop()
    results = {42: Summary(42), 43: Summary(43)}
    kept: dict[str, Handle] = {}

    def start(order: int) -> None:
        results[order].started = loop.now
        kept[f"rem{order}"] = loop.call_later(REMINDER_AFTER_MS, f"rem{order}", lambda: None)
        loop.run_cpu(SEND_MS)
        sock = Source(f"A{order}", ready_at=loop.now + STEPS["A"][1], data=ITEMS[order])
        kept[f"A{order}"] = loop.add_reader(sock, f"A{order}", lambda: on_reply(order, sock))

    def on_reply(order: int, sock: Source) -> None:
        results[order].replies["A"] = sock.recv(loop.now)
        loop.remove_reader(sock)
        loop.run_cpu(CHECK_MS)
        finish(results[order], loop.now, results[order].replies["A"])
        kept[f"rem{order}"].cancel()

    def hang_up() -> None:
        kept["A43"].cancel()
        kept["rem43"].cancel()

    loop.call_soon("go42", lambda: start(42))
    loop.call_soon("go43", lambda: start(43))
    kept["hang43"] = loop.call_at(HANG_UP_MS, "hang43", hang_up)
    loop.run()
    return loop, kept, results


# ---------------------------------------------------------------- part 3


def run_long_callback(slices: int) -> tuple[TinyLoop, dict[int, int], int]:
    """A packing plan of PLAN_MS on the loop, as one callback or as `slices` callbacks."""
    loop = TinyLoop()
    done: dict[str, int] = {}

    def check(order: int, sock: Source) -> None:
        sock.recv(loop.now)
        loop.remove_reader(sock)
        loop.run_cpu(CHECK_MS)

    def plan_part(left: int) -> None:
        loop.run_cpu(PLAN_MS // slices)
        if left > 1:
            loop.call_soon("plan", lambda: plan_part(left - 1))
        else:
            done["plan"] = loop.now

    def setup() -> None:
        for order, ready_at in REPLY_READY_MS.items():
            sock = Source(f"A{order}", ready_at=ready_at, data=ITEMS[order])
            loop.add_reader(sock, f"A{order}", lambda order=order, sock=sock: check(order, sock))
        loop.call_soon("plan", lambda: plan_part(slices))

    assert PLAN_MS % slices == 0
    loop.call_soon("setup", setup)
    loop.run()
    lags = {}
    for handle in loop.handles:
        if handle.kind == "reader":
            assert handle.ran_at is not None and handle.ready_at is not None
            lags[int(handle.label[1:])] = handle.ran_at - handle.ready_at
    return loop, lags, done["plan"]


# ---------------------------------------------------------------- part 4


def message_at(connection: int) -> int:
    return FIRST_MESSAGE_MS + (CONNECTIONS - 1 - connection) // MESSAGES_PER_MS


def run_many_waits() -> tuple[TinyLoop, int]:
    loop = TinyLoop()
    handled = 0

    def on_message(sock: Source) -> None:
        nonlocal handled
        sock.recv(loop.now)
        loop.remove_reader(sock)
        handled += 1  # handling costs 0 ms in this part

    def open_all() -> None:
        for c in range(CONNECTIONS):
            sock = Source(f"conn{c}", ready_at=message_at(c), data="where is my order?")
            loop.add_reader(sock, f"conn{c}", lambda sock=sock: on_message(sock))

    loop.call_soon("open", open_all)
    loop.run()
    return loop, handled


def stepper_many_waits() -> tuple[int, int, int]:
    """One thread reads connection 0, then 1, ...; each read blocks until its message."""
    now, worst_lag, pending, most_pending = 0, 0, 0, 0
    for c in range(CONNECTIONS):
        pending += 1  # the one read this thread is blocked in
        most_pending = max(most_pending, pending)
        now = max(now, message_at(c))
        worst_lag = max(worst_lag, now - message_at(c))
        pending -= 1
    return now, worst_lag, most_pending


def thread_per_connection_lag() -> int:
    """Counted, never created: thread c blocks on connection c alone, so it reads on arrival."""
    return max(message_at(c) - message_at(c) for c in range(CONNECTIONS))


# ---------------------------------------------------------------- turn rules


def check_turn_rules() -> None:
    """Small scripted checks of the rules the note states (and its challenge uses)."""
    loop, order = TinyLoop(), []
    sock = Source("s", ready_at=2)
    loop.add_reader(sock, "io", lambda: (order.append("io"), sock.recv(loop.now), loop.remove_reader(sock)))
    loop.call_at(2, "t1", lambda: order.append("t1"))
    loop.call_at(2, "t2", lambda: order.append("t2"))
    loop.call_at(1, "t0", lambda: order.append("t0"))
    loop.call_soon("s1", lambda: (order.append("s1"), loop.call_soon("s3", lambda: order.append("s3"))))
    loop.call_soon("s2", lambda: order.append("s2"))
    loop.call_soon("s4", lambda: order.append("s4")).cancel()
    loop.run()
    # FIFO ready queue; a callback added during a turn runs next turn; timers by
    # due time, ties by insertion; I/O callbacks join before due timers; a
    # cancelled handle is skipped when its turn comes.
    assert order == ["s1", "s2", "s3", "t0", "io", "t1", "t2"], order
    assert [row.ran for row in loop.rows] == [["s1", "s2", "~s4"], ["s3"], ["t0"], ["io", "t1", "t2"]]
    assert loop.skipped == Counter({"ready": 1})

    # Two sockets readable in one poll join earliest-readable first, even when
    # the later one was registered first.
    loop, order = TinyLoop(), []
    late, early = Source("late", ready_at=3), Source("early", ready_at=2)
    for src in (late, early):
        loop.add_reader(src, src.name, lambda src=src: (order.append(src.name), src.recv(loop.now), loop.remove_reader(src)))
    loop.call_soon("busy", lambda: loop.run_cpu(5))
    loop.run()
    assert order == ["early", "late"], order
    assert [(row.clock, row.ran) for row in loop.rows] == [(0, ["busy"]), (5, ["early", "late"])]


# ---------------------------------------------------------------- part 5


def real_observation() -> list[tuple[str, str]]:
    rows = []
    sel = selectors.DefaultSelector()
    left, right = socket.socketpair()
    try:
        left.setblocking(False)
        sel.register(left, selectors.EVENT_READ, data="reply for order 42")
        rows.append(("selectors.DefaultSelector()", type(sel).__name__))
        first = sel.select(timeout=0)
        assert first == []
        rows.append(("select(timeout=0) before any data", f"{len(first)} sockets ready"))
        try:
            left.recv(16)
            raise AssertionError("an empty non-blocking socket must not return data")
        except BlockingIOError:
            rows.append(("non-blocking recv() on the empty socket", "BlockingIOError"))
        right.sendall(b"x")
        second = sel.select(timeout=READY_WAIT_S)
        assert len(second) == 1 and second[0][0].fileobj is left and second[0][1] & selectors.EVENT_READ
        rows.append(("other end sends b'x'; select() waits", "1 socket ready: read"))
        assert left.recv(16) == b"x"
        rows.append(("recv() on the ready socket", "b'x' at once"))
        sel.unregister(left)
    finally:
        sel.close()
        left.close()
        right.close()

    # Write readiness: fill the send side until a non-blocking send would wait.
    sel = selectors.DefaultSelector()
    writer, reader = socket.socketpair()
    try:
        writer.setblocking(False)
        reader.setblocking(False)
        sel.register(writer, selectors.EVENT_WRITE)
        chunk = b"x" * WRITE_CHUNK
        # On Windows the pair is real TCP loopback: the stack may make room again
        # just after a send raised, so fill and re-check until a poll sees none.
        # Each round sends at most one chunk or polls once, so the loop is bounded.
        full_seen, saw_block = False, False
        for _ in range(MAX_WRITE_CHUNKS):
            try:
                writer.send(chunk)  # may accept only part of the chunk; returns the count
                continue
            except BlockingIOError:
                saw_block = True
            if sel.select(timeout=0) == []:
                full_seen = True
                break
        assert saw_block, "the send buffers never filled within the cap"
        rows.append(("non-blocking send() until buffers fill", "BlockingIOError"))
        assert full_seen, "the writer never polled as not writable within the cap"
        rows.append(("select(timeout=0) for EVENT_WRITE", "0 sockets writable"))
        while True:
            try:
                reader.recv(1 << 20)
            except BlockingIOError:
                break
        writable = sel.select(timeout=READY_WAIT_S)
        assert len(writable) == 1 and writable[0][1] & selectors.EVENT_WRITE
        rows.append(("other end reads all; select() waits", "1 socket writable"))
        sel.unregister(writer)
    finally:
        sel.close()
        writer.close()
        reader.close()

    loop = asyncio.new_event_loop()
    try:
        rows.append(("asyncio.new_event_loop()", type(loop).__name__))
        log: list[str] = []
        loop.call_soon(lambda: (log.append("a"), loop.call_soon(lambda: (log.append("a2"), loop.stop()))))
        loop.call_soon(lambda: log.append("b"))
        loop.call_soon(lambda: log.append("c")).cancel()
        loop.run_forever()
        assert log == ["a", "b", "a2"], log
        rows.append(("call_soon a, b, c; cancel c; a adds a2", "ran " + ", ".join(log)))
    finally:
        loop.close()
    assert threading.active_count() == 1
    return rows


# ---------------------------------------------------------------- output


def main() -> None:
    console = Console()
    orders = tuple(ARRIVE_MS)
    console.print("[bold]A tiny event loop vs a blocking stepper, one thread each[/bold]")
    console.print(
        f"Order summary: A lookup, B stock check, C shipping quote (send {SEND_MS} ms, wait "
        f"{STEPS['A'][1]}/{STEPS['B'][1]}/{STEPS['C'][1]} ms, check {CHECK_MS} ms), then D build "
        f"{BUILD_MS} ms. B and C need A; D needs B and C. Orders 41, 42, 43, 99 arrive at "
        f"{', '.join(str(ms) for ms in ARRIVE_MS.values())} ms; order 99 is missing."
    )
    console.print(
        "[bold]Predict first:[/bold] with one thread, when is the last summary done if every read "
        "blocks, and if a readiness loop runs the callbacks? How many loop turns will it take, "
        "and how many replies can be awaited at once?\n"
    )

    step_results, step = run_stepper(orders)
    check_turn_rules()
    loop_results, loop, most_in_progress = run_loop(orders)

    # Same work, same outcomes.
    for order in orders:
        assert step_results[order].outcome == loop_results[order].outcome
    assert loop_results[MISSING].outcome == f"error: order {MISSING} not found"
    one_summary = 3 * (SEND_MS + CHECK_MS) + sum(w for _, w in STEPS.values()) + BUILD_MS
    missing_one = SEND_MS + STEPS["A"][1] + CHECK_MS
    step_done = [step_results[o].done_at for o in (41, 42, 43, 99)]
    assert step_done == [one_summary, 2 * one_summary, 3 * one_summary, 3 * one_summary + missing_one]
    assert loop.busy_ms == step["busy"] == len(ITEMS) * (3 * (SEND_MS + CHECK_MS) + BUILD_MS) + 2
    loop_last = max(r.done_at for r in loop_results.values())
    step_last = max(step_done)
    assert loop_last < step_last
    # The loop always had a callback to run, so it reached AP 0.2's floor W/N.
    assert loop_last == loop.now == loop.busy_ms and loop.idle_ms == 0
    assert loop.max_readers > 1 and most_in_progress == len(orders)
    assert step["in_progress"] == 1 and step["waits"] == 1
    assert loop.turn == 9 and loop.max_readers == 7 and loop.max_ready == 5
    assert {o: r.done_at for o, r in loop_results.items()} == {41: 20, 42: 21, 43: 23, 99: 14}
    assert threading.active_count() == 1
    for handle in loop.handles:
        assert handle.ran_at is not None, f"{handle.label} never ran"
        if handle.kind == "reader":
            assert handle.ran_at >= handle.ready_at
    assert len(loop.rows) == loop.turn

    console.print("Key: goNN = order NN arrives and sends A; ANN/BNN/CNN = that reply is")
    console.print("checked (A also sends B and C); DNN = build. Clock = when the turn's")
    console.print("callbacks start. Ready = callbacks in the ready queue at that moment")
    console.print("(a cancelled call_soon handle still counts; cancelled timers and readers")
    console.print("are dropped before it). Timers and readers = still pending after the turn.")
    turns = Table(title="Part 1: the readiness loop, turn by turn")
    for name, width in (("Turn", 4), ("Clock", 5), ("Ready", 5), ("Callbacks run", 26), ("Timers", 6), ("Readers", 7)):
        turns.add_column(name, justify="left" if name == "Callbacks run" else "right", width=width)
    for row in loop.rows:
        turns.add_row(str(row.turn), str(row.clock), str(row.ready), " ".join(row.ran), str(row.timers), str(row.readers))
    console.print(turns)

    done_table = Table(title="Done at (virtual ms)")
    for name, width in (("Order", 5), ("Outcome", 28), ("Stepper", 7), ("Loop", 4)):
        done_table.add_column(name, justify="left" if name == "Outcome" else "right", width=width)
    for order in orders:
        done_table.add_row(
            str(order), loop_results[order].outcome, str(step_results[order].done_at), str(loop_results[order].done_at)
        )
    console.print(done_table)

    compare = Table(title="Part 1: same work, one thread each")
    for name, width in (
        ("Approach", 10), ("Threads", 7), ("Most in progress", 8), ("Most waits pending", 7),
        ("Reads or turns", 5), ("Busy ms", 4), ("Idle ms", 4), ("Last done", 4),
    ):
        compare.add_column(name, justify="left" if name == "Approach" else "right", width=width)
    compare.add_row(
        "Blocking stepper", "1", str(step["in_progress"]), str(step["waits"]), f"{step['reads']} r",
        str(step["busy"]), str(step["blocked"]), str(step_last),
    )
    compare.add_row(
        "Readiness loop", "1", str(most_in_progress), str(loop.max_readers), f"{loop.turn} t",
        str(loop.busy_ms), str(loop.idle_ms), str(loop_last),
    )
    console.print(compare)
    console.print(
        f"r = blocking reads; t = loop turns. Most callbacks ready in one turn: {loop.max_ready}. "
        "Idle = the thread had nothing it could run (the stepper: blocked in a read)."
    )

    # Part 2
    c_loop, kept, c_results = run_cancellation()
    assert c_results[42].done_at is not None and c_results[43].done_at is None
    assert kept["A43"].ran_at is None and kept["rem42"].ran_at is None and kept["rem43"].ran_at is None
    assert c_loop.skipped == Counter({"reader": 1, "timer": 2})
    assert c_loop.now < min(kept["rem42"].when, kept["rem43"].when)
    console.print(
        f"\n[bold]Part 2: cancelled handles.[/bold] Lookups 42 and 43 start at 0 ms; each sets a "
        f"reminder timer due {REMINDER_AFTER_MS} ms after it starts and cancels it when done. "
        f"43's customer hangs up at {HANG_UP_MS} ms: that cancels 43's reader and reminder. "
        "~name = a cancelled handle the loop skipped."
    )
    c_table = Table()
    for name, width in (("Turn", 4), ("Clock", 5), ("Ready", 5), ("Callbacks run", 26), ("Timers", 6), ("Readers", 7)):
        c_table.add_column(name, justify="left" if name == "Callbacks run" else "right", width=width)
    for row in c_loop.rows:
        c_table.add_row(str(row.turn), str(row.clock), str(row.ready), " ".join(row.ran), str(row.timers), str(row.readers))
    console.print(c_table)
    console.print(
        f"Skipped: {c_loop.skipped['reader']} cancelled reader, {c_loop.skipped['timer']} cancelled "
        f"timers. 42 done at {c_results[42].done_at} ms; 43 never completes. The loop went idle at "
        f"{c_loop.now} ms, without waiting for reminders due at {kept['rem42'].when} and "
        f"{kept['rem43'].when} ms."
    )

    # Part 3
    one_loop, one_lags, one_plan = run_long_callback(slices=1)
    cut_loop, cut_lags, cut_plan = run_long_callback(slices=CUT_SLICES)
    assert one_loop.busy_ms == cut_loop.busy_ms == PLAN_MS + len(REPLY_READY_MS) * CHECK_MS
    assert min(one_lags.values()) >= PLAN_MS - max(REPLY_READY_MS.values())
    assert max(cut_lags.values()) < min(one_lags.values())
    assert cut_plan > one_plan
    assert one_lags == {41: 9, 42: 9, 43: 9} and one_loop.turn == 3 and one_plan == 10
    assert cut_lags == {41: 1, 42: 2, 43: 2} and cut_loop.turn == 11 and cut_plan == 13
    console.print(
        f"\n[bold]Part 3: one long callback.[/bold] A packing plan computes {PLAN_MS} ms on the "
        f"loop, starting at 0 ms. Replies for 41, 42, 43 become readable at "
        f"{', '.join(str(ms) for ms in REPLY_READY_MS.values())} ms; each check costs {CHECK_MS} ms. "
        "Lag = when a ready callback starts minus when it became ready."
    )
    lag_table = Table()
    for name, width in (("Plan runs as", 22), ("Lag 41", 6), ("Lag 42", 6), ("Lag 43", 6), ("Plan done", 4), ("Turns", 5)):
        lag_table.add_column(name, justify="left" if name == "Plan runs as" else "right", width=width)
    for label, lp, lags, plan_done in (
        (f"one {PLAN_MS} ms callback", one_loop, one_lags, one_plan),
        (f"{CUT_SLICES} callbacks of {PLAN_MS // CUT_SLICES} ms", cut_loop, cut_lags, cut_plan),
    ):
        lag_table.add_row(label, *(str(lags[o]) for o in REPLY_READY_MS), str(plan_done), str(lp.turn))
    console.print(lag_table)

    # Part 4
    many, handled = run_many_waits()
    step_end, step_worst, step_pending = stepper_many_waits()
    distinct_times = len({message_at(c) for c in range(CONNECTIONS)})
    loop_lags = [h.ran_at - h.ready_at for h in many.handles if h.kind == "reader"]
    assert handled == CONNECTIONS and many.max_readers == CONNECTIONS
    assert many.turn == 1 + distinct_times and max(loop_lags) == 0
    assert many.max_ready == MESSAGES_PER_MS
    assert step_worst == message_at(0) - message_at(CONNECTIONS - 1) > 0
    assert step_pending == 1 and step_end == message_at(0)
    console.print(
        f"\n[bold]Part 4: {CONNECTIONS:,} waits, one thread (counted).[/bold] {CONNECTIONS:,} customer "
        f"connections are open at 0 ms. Messages arrive from {message_at(CONNECTIONS - 1)} ms, "
        f"{MESSAGES_PER_MS} per ms, the last on connection 0. Handling costs 0 ms here."
    )
    many_table = Table()
    for name, width in (("Approach", 24), ("Threads", 7), ("Most waits pending", 7), ("Turns", 5), ("Worst lag", 5)):
        many_table.add_column(name, justify="left" if name == "Approach" else "right", width=width)
    many_table.add_row("Readiness loop", "1", f"{many.max_readers:,}", str(many.turn), str(max(loop_lags)))
    many_table.add_row("Blocking stepper", "1", str(step_pending), "-", str(step_worst))
    many_table.add_row(
        "Thread per connection", f"{CONNECTIONS:,}", f"{CONNECTIONS:,}", "-", str(thread_per_connection_lag())
    )
    console.print(many_table)
    console.print("The thread-per-connection row is counted, never created.")

    console.print(
        "\n[bold]Deterministic model[/bold] (parts 1-4). Costs are the standard workload's invented "
        "inputs on a virtual clock; polling, registering, and switching callbacks cost 0 ms. "
        "Not measured: real elapsed time, real sockets in parts 1-4, the OS's polling cost, or "
        "memory per waiting request."
    )

    rows = real_observation()
    real = Table(title="Part 5: real selector, socket pairs, and asyncio loop")
    real.add_column("Step", width=40)
    real.add_column("What happened", width=27)
    for step_name, result in rows:
        real.add_row(step_name, result)
    console.print(real)
    console.print(
        f"Local observation ({platform.system()}, CPython {platform.python_version()}): outcomes "
        "and order only, no timing or byte counts. All sockets, selectors, and the loop were closed."
    )

    console.print("\n[bold yellow]Key Architect Insight[/bold yellow]")
    console.print(
        f"One loop thread kept up to {loop.max_readers} replies pending in part 1 and "
        f"{many.max_readers:,} in part 4: a waiting request costs a registration, not a thread. "
        f"Part 1's last summary was done at {loop_last} ms instead of {step_last} ms with the same "
        f"{loop.busy_ms} ms of work, in {loop.turn} turns. The price: every callback shares that "
        f"thread, so one {PLAN_MS} ms callback made ready replies wait {min(one_lags.values())} ms."
    )


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    main()
