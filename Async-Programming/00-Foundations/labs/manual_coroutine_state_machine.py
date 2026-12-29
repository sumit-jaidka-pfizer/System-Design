r"""Pseudocode coroutine vs explicit states: three ways to write one paused lookup.

The same order lookup (send the request 1 ms, wait for the orders store, check
the reply 1 ms) is written three ways: (1) a coroutine, using a plain Python
generator as the real mechanism behind a pseudocode `await`, (2) an explicit
state machine with a transition table, and (3) continuation functions. One tiny
scheduler (a virtual clock plus an event queue ordered by due time) drives
orders 42, 99, and 43 through each form on one worker. The lab asserts that the
three forms produce identical traces, shows what each paused lookup keeps,
rejects impossible replies, and repeats the batch with a store call that holds
the worker while it waits.

Deterministic model: costs are invented inputs on a virtual clock, and the
store and scheduler are simulated. The saved states it prints are read from
this run's real generator frames, objects, and closures.

Run from the workspace root on Windows:
    .\.venv\Scripts\python.exe .\Async-Programming\00-Foundations\labs\manual_coroutine_state_machine.py
"""

import dis
import heapq
import inspect
import threading
from collections.abc import Callable, Generator
from dataclasses import dataclass, field
from functools import partial

from rich.console import Console
from rich.table import Table
from rich.text import Text

SEND_MS = 1
CHECK_MS = 1
ORDERS_STORE = {42: "2 items, packed", 43: "3 items, packed"}
# The store answers each order at its own speed, so the replies come back in a different order from the requests.
STORE_WAIT_MS = {42: 5, 99: 2, 43: 3}
ARRIVALS = ((42, 0), (99, 1), (43, 2))
MAX_EVENTS = 50

type Outcome = tuple[str, str]


@dataclass(frozen=True)
class Reply:
    order_id: int
    record: str | None


@dataclass(frozen=True)
class Wait:
    """The request is sent and the worker is free: resume the lookup when the reply event comes."""

    order_id: int
    wait_ms: int


@dataclass(frozen=True)
class Ready:
    """The reply is already here, because the store call kept the worker through the wait."""

    reply: Reply


type Awaited = Wait | Ready


class Rejected(Exception):
    """An event that the lookup's current state does not allow."""


def store_reply(order_id: int) -> Reply:
    return Reply(order_id, ORDERS_STORE.get(order_id))


def check(order_id: int, reply: Reply) -> Outcome:
    assert reply.order_id == order_id, f"lookup {order_id} resumed with the reply for order {reply.order_id}"
    if reply.record is None:
        return ("error", f"order {order_id} not found")
    return ("result", reply.record)


@dataclass
class PausingStore:
    """Sends the request, then hands back a Wait at once: a non-blocking call."""

    desk: Desk

    def get(self, order_id: int) -> Awaited:
        self.desk.run(order_id, SEND_MS)
        return Wait(order_id, STORE_WAIT_MS[order_id])


@dataclass
class BlockingStore:
    """Sends the request, then keeps the worker until the reply is there: a blocking call."""

    desk: Desk

    def get(self, order_id: int) -> Awaited:
        self.desk.run(order_id, SEND_MS)
        self.desk.hold(order_id, STORE_WAIT_MS[order_id])
        return Ready(store_reply(order_id))


# Form 1, a coroutine written as a plain generator. Pseudocode: reply = await orders_store.get(order_id)
def lookup_coroutine(order_id: int, desk: Desk) -> Generator[Awaited, Reply, Outcome]:
    reply = yield desk.orders_store.get(order_id)
    desk.run(order_id, CHECK_MS)
    return check(order_id, reply)


# Form 2, an explicit state machine: the state field is the resume point, the other fields are the saved values.
START, WAITING, DONE = "START", "WAITING", "DONE"


@dataclass
class LookupMachine:
    order_id: int
    desk: Desk
    state: str = START
    outcome: Outcome | None = None

    def send_request(self, reply: Reply | None) -> Awaited | None:
        return self.desk.orders_store.get(self.order_id)

    def check_reply(self, reply: Reply | None) -> Awaited | None:
        assert reply is not None
        self.desk.run(self.order_id, CHECK_MS)
        self.outcome = check(self.order_id, reply)
        return None

    def handle(self, event: str, reply: Reply | None = None) -> Awaited | None:
        rule = TRANSITIONS.get((self.state, event))
        if rule is None:
            raise Rejected(f"no ({self.state}, {event})")
        action, next_state = rule
        awaited = action(self, reply)
        self.state = next_state
        return awaited


type Action = Callable[[LookupMachine, Reply | None], Awaited | None]

TRANSITIONS: dict[tuple[str, str], tuple[Action, str]] = {
    (START, "start"): (LookupMachine.send_request, WAITING),
    (WAITING, "reply"): (LookupMachine.check_reply, DONE),
}


# Form 3, continuation functions: start_lookup runs up to the wait and hands back the rest of the work as a function.
def start_lookup(order_id: int, desk: Desk) -> tuple[Awaited, Callable[[Reply], Outcome]]:
    awaited = desk.orders_store.get(order_id)

    def check_reply(reply: Reply) -> Outcome:
        desk.run(order_id, CHECK_MS)
        return check(order_id, reply)

    return awaited, check_reply


@dataclass(frozen=True)
class Saved:
    """What one lookup keeps right now: its status, a generator's resume line, and its saved values."""

    status: str
    line: int | None
    values: dict[str, object]


# The three adapters below are plumbing: they give the scheduler one way to start and resume every form.
class CoroutineForm:
    name = "Coroutine"

    def __init__(self, order_id: int, desk: Desk) -> None:
        self.gen = lookup_coroutine(order_id, desk)
        self.outcome: Outcome | None = None

    def start(self) -> Awaited | None:
        return self._send(None)

    def resume(self, reply: Reply) -> Awaited | None:
        return self._send(reply)

    def _send(self, value: Reply | None) -> Awaited | None:
        before = inspect.getgeneratorstate(self.gen)
        try:
            return self.gen.send(value)
        except StopIteration as finished:
            if before == inspect.GEN_CLOSED:  # a finished generator has nothing left to run
                raise Rejected("StopIteration") from None
            self.outcome = finished.value
            return None
        except TypeError:
            if before == inspect.GEN_CREATED and value is not None:  # Python refuses a value before the first pause
                raise Rejected("TypeError") from None
            raise

    def saved(self) -> Saved:
        frame = self.gen.gi_frame
        line = None if frame is None else frame.f_lineno
        return Saved(inspect.getgeneratorstate(self.gen), line, dict(inspect.getgeneratorlocals(self.gen)))


class MachineForm:
    name = "State machine"

    def __init__(self, order_id: int, desk: Desk) -> None:
        self.machine = LookupMachine(order_id, desk)

    @property
    def outcome(self) -> Outcome | None:
        return self.machine.outcome

    def start(self) -> Awaited | None:
        return self.machine.handle("start")

    def resume(self, reply: Reply) -> Awaited | None:
        return self.machine.handle("reply", reply)

    def saved(self) -> Saved:
        machine = self.machine
        values: dict[str, object] = {"order_id": machine.order_id, "desk": machine.desk}
        if machine.outcome is not None:
            values["outcome"] = machine.outcome
        return Saved(machine.state, None, values)


class ContinuationForm:
    name = "Continuations"

    def __init__(self, order_id: int, desk: Desk) -> None:
        self.order_id, self.desk = order_id, desk
        self.continuation: Callable[[Reply], Outcome] | None = None
        self.outcome: Outcome | None = None

    def start(self) -> Awaited | None:
        awaited, self.continuation = start_lookup(self.order_id, self.desk)
        return awaited

    def resume(self, reply: Reply) -> Awaited | None:
        if self.continuation is None:
            raise Rejected("already used" if self.outcome is not None else "nothing saved")
        continuation, self.continuation = self.continuation, None  # a continuation runs once, then is dropped
        self.outcome = continuation(reply)
        return None

    def saved(self) -> Saved:
        if self.continuation is None:
            return Saved("used, dropped" if self.outcome is not None else "nothing saved", None, {})
        return Saved(self.continuation.__name__, None, dict(inspect.getclosurevars(self.continuation).nonlocals))


type Form = CoroutineForm | MachineForm | ContinuationForm
FORMS = (CoroutineForm, MachineForm, ContinuationForm)
PAUSED_STATUS = {CoroutineForm.name: inspect.GEN_SUSPENDED, MachineForm.name: WAITING, ContinuationForm.name: "check_reply"}


@dataclass
class Op:
    """One lookup in the batch, and what the scheduler saw happen to it."""

    order_id: int
    arrives_ms: int
    form: Form
    start_ms: int = -1
    done_ms: int = -1
    pauses: list[tuple[int, int, int]] = field(default_factory=list)  # (paused at, reply due, resumed at)


@dataclass(order=True)
class TimerEvent:
    due_ms: int
    seq: int  # the tie rule: events due at the same time run in the order they were added
    label: str = field(compare=False)
    action: Callable[[], None] = field(compare=False)


class Desk:
    """The tiny scheduler: one worker, a virtual clock, and an event queue ordered by due time."""

    def __init__(self, store: type[PausingStore | BlockingStore | FailingStore]) -> None:
        self.now_ms = 0
        self.queue: list[TimerEvent] = []
        self.added = 0
        self.added_log: list[str] = []  # labels in the order they were added, kept apart from the queue
        self.orders_store = store(self)
        self.taken: list[tuple[int, int, int, str]] = []  # (due, seq, taken at, label)
        self.work: list[tuple[int, int, int, str]] = []  # (order, from, to, "run" or "held")
        self.paused: dict[int, Op] = {}
        self.most_paused: tuple[int, int, dict[int, Saved]] = (0, 0, {})  # (count, at ms, saved states)

    def call_at(self, due_ms: int, label: str, action: Callable[[], None]) -> None:
        assert due_ms >= self.now_ms, f"{label} would be due in the past"
        heapq.heappush(self.queue, TimerEvent(due_ms, self.added, label, action))
        self.added += 1
        self.added_log.append(label)

    def run(self, order_id: int, ms: int) -> None:
        self.work.append((order_id, self.now_ms, self.now_ms + ms, "run"))
        self.now_ms += ms

    def hold(self, order_id: int, ms: int) -> None:
        # A blocking wait: the clock moves on, and the worker can do nothing else meanwhile.
        self.work.append((order_id, self.now_ms, self.now_ms + ms, "held"))
        self.now_ms += ms

    def run_until_idle(self) -> None:
        while self.queue:
            assert len(self.taken) < MAX_EVENTS, "the scheduler did not finish"
            event = heapq.heappop(self.queue)
            self.now_ms = max(self.now_ms, event.due_ms)  # a busy worker takes a due event when it is free again
            self.taken.append((event.due_ms, event.seq, self.now_ms, event.label))
            event.action()

    def begin(self, op: Op) -> None:
        op.start_ms = self.now_ms
        self.carry_on(op, op.form.start())

    def deliver(self, op: Op, reply: Reply) -> None:
        paused_ms, due_ms, _ = op.pauses[-1]
        op.pauses[-1] = (paused_ms, due_ms, self.now_ms)
        del self.paused[op.order_id]
        self.carry_on(op, op.form.resume(reply))

    def carry_on(self, op: Op, awaited: Awaited | None) -> None:
        while isinstance(awaited, Ready):  # nothing left to wait for: resume at once, keeping the worker
            awaited = op.form.resume(awaited.reply)
        if awaited is None:
            op.done_ms = self.now_ms
            return
        due_ms = self.now_ms + awaited.wait_ms
        op.pauses.append((self.now_ms, due_ms, -1))
        self.paused[op.order_id] = op
        self.call_at(due_ms, f"reply {op.order_id}", partial(self.deliver, op, store_reply(awaited.order_id)))
        if len(self.paused) > self.most_paused[0]:
            self.most_paused = (len(self.paused), self.now_ms, {o: p.form.saved() for o, p in self.paused.items()})


@dataclass
class Batch:
    desk: Desk
    ops: list[Op]

    @property
    def last_done_ms(self) -> int:
        return max(op.done_ms for op in self.ops)

    def worker_ms(self, kind: str) -> int:
        return sum(end - start for _, start, end, used in self.desk.work if used == kind)

    def marks(self, op: Op) -> str:
        line = [" "] * op.done_ms
        for order_id, start, end, kind in self.desk.work:
            if order_id == op.order_id:
                line[start:end] = ("1" if kind == "run" else "#") * (end - start)
        for paused_ms, due_ms, resumed_ms in op.pauses:
            line[paused_ms:due_ms] = "." * (due_ms - paused_ms)
            line[due_ms:resumed_ms] = "-" * (resumed_ms - due_ms)
        return "".join(line)

    def trace(self) -> tuple[object, ...]:
        ops = [(op.order_id, op.start_ms, op.done_ms, op.pauses, op.form.outcome) for op in self.ops]
        return (self.desk.taken, self.desk.work, ops)


def run_batch(form: type[Form], store: type[PausingStore | BlockingStore]) -> Batch:
    desk = Desk(store)
    ops = [Op(order_id, arrives_ms, form(order_id, desk)) for order_id, arrives_ms in ARRIVALS]
    for op in ops:
        desk.call_at(op.arrives_ms, f"arrive {op.order_id}", partial(desk.begin, op))
    desk.run_until_idle()
    return Batch(desk, ops)


def check_batch(batch: Batch) -> None:
    desk = batch.desk
    assert not desk.queue and not desk.paused, "a lookup was left paused"
    dues = [due_ms for due_ms, _, _, _ in desk.taken]
    assert dues == sorted(dues), "events were not taken in due-time order"
    position = {label: index for index, label in enumerate(desk.added_log)}
    assert len(position) == len(desk.added_log) == len(desk.taken)
    for (due_a, _, _, label_a), (due_b, _, _, label_b) in zip(desk.taken, desk.taken[1:]):
        assert due_a < due_b or position[label_a] < position[label_b], "a tie was not taken in the order added"
    busy = {ms for _, start, end, _ in desk.work for ms in range(start, end)}
    for due_ms, _, taken_ms, label in desk.taken:
        assert all(ms in busy for ms in range(due_ms, taken_ms)), f"{label} waited while the worker was free"
    for (_, _, end, _), (_, start, _, _) in zip(desk.work, desk.work[1:]):
        assert end <= start, "two steps used the one worker at the same time"
    for op in batch.ops:
        own = [(end - start, kind) for order_id, start, end, kind in desk.work if order_id == op.order_id]
        assert sum(ms for ms, kind in own if kind == "run") == SEND_MS + CHECK_MS
        held_ms = sum(ms for ms, kind in own if kind == "held")
        paused_ms = sum(due - paused for paused, due, _ in op.pauses)
        assert held_ms + paused_ms == STORE_WAIT_MS[op.order_id], f"order {op.order_id}'s waits do not add up to its store wait"
        assert all(paused < due <= resumed for paused, due, resumed in op.pauses)
        assert op.arrives_ms <= op.start_ms < op.done_ms
        record = ORDERS_STORE.get(op.order_id)
        assert op.form.outcome == (("result", record) if record else ("error", f"order {op.order_id} not found"))
    paused_per_ms = [sum(batch.marks(op)[ms:ms + 1] == "." for op in batch.ops) for ms in range(batch.last_done_ms)]
    assert max(paused_per_ms) == desk.most_paused[0], "the trace and the scheduler disagree on how many were paused"


def check_tie_rule() -> None:
    """Many events due at the same times: the queue must hand them back by due time, then in the order added."""
    desk = Desk(PausingStore)
    ran: list[int] = []
    for n in range(8):
        # The labels sort in the reverse of the order added, so a queue that broke ties by label would fail.
        desk.call_at(2 if n % 2 else 1, f"probe {7 - n}", partial(ran.append, n))
    desk.run_until_idle()
    assert ran == [0, 2, 4, 6, 1, 3, 5, 7], "the event queue did not return events by due time, ties in the order added"


class StoreDown(Exception):
    """The orders store could not take the request."""


@dataclass
class FailingStore:
    """Fails before sending anything, to check what a failed action leaves behind."""

    desk: Desk

    def get(self, order_id: int) -> Awaited:
        raise StoreDown(f"orders store down; no request sent for order {order_id}")


def check_failed_action() -> None:
    """A failed action must leave the state as it was, not WAITING for a reply to a request never sent."""
    machine = LookupMachine(42, Desk(FailingStore))
    try:
        machine.handle("start")
    except StoreDown:
        assert machine.state == START, "a failed action still moved the machine to its next state"
        return
    raise AssertionError("the failing store did not fail")


def refuse(lookup: Form, desk: Desk) -> str:
    before = (lookup.saved(), lookup.outcome, len(desk.work))
    try:
        lookup.resume(store_reply(42))
    except Rejected as refusal:
        assert (lookup.saved(), lookup.outcome, len(desk.work)) == before, "a rejected reply changed the lookup"
        return str(refusal)
    raise AssertionError(f"{lookup.name}: a reply that its state does not allow was accepted")


def walk_order_42(form: type[Form]) -> tuple[list[Saved], list[str]]:
    """Created, a reply too early, paused, done, a second reply: the saved state at each step."""
    desk = Desk(PausingStore)
    lookup = form(42, desk)
    states, refusals = [lookup.saved()], [refuse(lookup, desk)]
    assert isinstance(lookup.start(), Wait)
    states.append(lookup.saved())
    assert lookup.resume(store_reply(42)) is None and lookup.outcome == ("result", ORDERS_STORE[42])
    states.append(lookup.saved())
    refusals.append(refuse(lookup, desk))
    return states, refusals


def show_values(values: dict[str, object]) -> str:
    plain = [f"{name}={value}" for name, value in values.items() if isinstance(value, int | str)]
    references = [name for name, value in values.items() if not isinstance(value, int | str)]
    return ", ".join(plain + references) or "-"


def cell(form_name: str, saved: Saved) -> str:
    lines = [saved.status]
    if form_name == CoroutineForm.name:
        lines.append("no frame" if saved.line is None else f"at line {saved.line}")
    lines.append(show_values(saved.values))
    return "\n".join(lines)


def in_order(ops: list[Op], key: Callable[[Op], int]) -> str:
    return ", ".join(str(op.order_id) for op in sorted(ops, key=key))


def main() -> None:
    console = Console()
    check_tie_rule()
    check_failed_action()
    batches = {store: [run_batch(form, store) for form in FORMS] for store in (PausingStore, BlockingStore)}
    for runs in batches.values():
        for batch in runs:
            check_batch(batch)
        assert runs[0].trace() == runs[1].trace() == runs[2].trace(), "the three forms produced different traces"
    pausing, blocking = batches[PausingStore][0], batches[BlockingStore][0]
    alone_ms = {order_id: SEND_MS + STORE_WAIT_MS[order_id] + CHECK_MS for order_id, _ in ARRIVALS}

    # Non-blocking store: several lookups paused at once, replies out of order, one tie.
    count, at_ms, _ = pausing.desk.most_paused
    assert pausing.worker_ms("held") == 0 and count == len(ARRIVALS)
    assert in_order(pausing.ops, lambda op: op.pauses[0][2]) != in_order(pausing.ops, lambda op: op.start_ms)
    replies = [taken for taken in pausing.desk.taken if taken[3].startswith("reply")]
    first, second = next((a, b) for a, b in zip(replies, replies[1:]) if a[0] == b[0])
    assert first[2] < second[2], "of two replies due together, one must wait for the worker"
    assert pausing.last_done_ms >= max(arrives_ms + alone_ms[order_id] for order_id, arrives_ms in ARRIVALS)
    # Blocking store: same code, but every wait holds the worker, so the batch takes the sum of the lookups.
    assert blocking.desk.most_paused[0] == 0 and blocking.worker_ms("held") == sum(STORE_WAIT_MS.values())
    assert ARRIVALS[0][1] == 0 and all(op.arrives_ms <= prev.done_ms for prev, op in zip(blocking.ops, blocking.ops[1:]))
    assert blocking.last_done_ms == sum(alone_ms.values()) > pausing.last_done_ms
    assert all(op.start_ms > op.arrives_ms for op in blocking.ops[1:])

    yield_lines = [ins.positions.lineno for ins in dis.get_instructions(lookup_coroutine) if ins.opname == "YIELD_VALUE"]
    source, first_line = inspect.getsourcelines(lookup_coroutine)
    def_line = lookup_coroutine.__code__.co_firstlineno
    assert len(yield_lines) == 1 and "yield" in source[yield_lines[0] - first_line] and def_line == first_line
    yield_line = yield_lines[0]
    for form, batch in zip(FORMS, batches[PausingStore]):
        _, _, snapshot = batch.desk.most_paused
        for order_id, saved in snapshot.items():
            assert saved.status == PAUSED_STATUS[form.name] and saved.values == {"order_id": order_id, "desk": batch.desk}
            assert form is not CoroutineForm or saved.line == yield_line
    walks = {form.name: walk_order_42(form) for form in FORMS}
    coroutine_states = [(saved.status, saved.line) for saved in walks[CoroutineForm.name][0]]
    assert coroutine_states == [
        (inspect.GEN_CREATED, def_line), (inspect.GEN_SUSPENDED, yield_line), (inspect.GEN_CLOSED, None)
    ]
    assert [saved.status for saved in walks[MachineForm.name][0]] == [START, WAITING, DONE]
    assert [saved.status for saved in walks[ContinuationForm.name][0]] == ["nothing saved", "check_reply", "used, dropped"]
    assert all(set(states[1].values) == {"order_id", "desk"} for states, _ in walks.values())
    assert threading.active_count() == 1

    console.print("[bold]Three ways to write one paused lookup, on one worker and a virtual clock[/bold]")
    console.print(
        f"Lookup: send the request {SEND_MS} ms, wait for the orders store, check the reply {CHECK_MS} ms. "
        "Store waits: " + ", ".join(f"{ms} ms for order {o}" for o, ms in STORE_WAIT_MS.items()) + ". "
        "Orders " + ", ".join(str(o) for o, _ in ARRIVALS) + " arrive at "
        + ", ".join(str(a) for _, a in ARRIVALS) + " ms; one worker runs every step. "
        "Order 99 is not in the store, so its lookup ends in an error."
    )
    console.print(
        "Scheduler: take the event with the earliest due time; events due at the same time go in the order "
        "they were added. A busy worker takes a due event when it is free again."
    )
    rules = ", ".join(f"({state}, {event}) -> {after}" for (state, event), (_, after) in TRANSITIONS.items())
    console.print(f"Transition table: {rules}. Any other (state, event) pair is rejected.")
    console.print(
        "[bold]Predict first:[/bold] in which order do 42, 99, and 43 resume and finish, and at what times? "
        "What must each paused lookup keep so that it can carry on? If the store call held the worker "
        "through its wait, when would the last lookup be done?\n"
    )

    console.print(
        "Key: 1 = running on the worker, . = paused, waiting for the store, # = waiting for the store while "
        "holding the worker, - = ready to resume, but the worker is busy, blank = done or not started yet."
    )
    timeline = Table(title="The batch, identical in all three forms (asserted)")
    timeline.add_column("Store call", width=12)
    timeline.add_column("Order", justify="right", width=5)
    timeline.add_column("".join(f"{ms:<5}" for ms in range(0, blocking.last_done_ms, 5)) + " ms", no_wrap=True)
    for column, width in (("Arrives", 7), ("Starts", 6), ("Done at", 7)):
        timeline.add_column(column, justify="right", width=width)
    summary = Table(title="What the one worker did (virtual ms)")
    summary.add_column("Store call", width=12)
    for column, width in (("Last done", 5), ("Running", 7), ("Stuck", 5), ("Idle", 4), ("Most paused at once", 7)):
        summary.add_column(column, justify="right", width=width)
    for label, batch in (("Non-blocking", pausing), ("Blocking", blocking)):
        for number, op in enumerate(batch.ops, 1):
            timeline.add_row(
                label if number == 1 else "", str(op.order_id), Text(batch.marks(op)), str(op.arrives_ms),
                str(op.start_ms), str(op.done_ms), end_section=number == len(batch.ops),
            )
        running_ms, held_ms = batch.worker_ms("run"), batch.worker_ms("held")
        summary.add_row(
            label, str(batch.last_done_ms), str(running_ms), str(held_ms),
            str(batch.last_done_ms - running_ms - held_ms), str(batch.desk.most_paused[0]),
        )
    console.print(timeline)
    console.print(summary)
    console.print("Stuck = ms the worker held a waiting lookup (#) and could do nothing else.")

    points = Table(title="Continuation points, non-blocking store (virtual ms)")
    for column, width in (("Order", 5), ("Paused at", 6), ("Reply arrives", 7), ("Resumed at", 7), ("Done at", 4)):
        points.add_column(column, justify="right", width=width)
    points.add_column("Outcome", width=25)
    for op in pausing.ops:
        (paused_ms, due_ms, resumed_ms), outcome = op.pauses[0], op.form.outcome
        assert outcome is not None
        points.add_row(
            str(op.order_id), str(paused_ms), str(due_ms), str(resumed_ms), str(op.done_ms), f"{outcome[0]}: {outcome[1]}"
        )
    console.print(points)
    first_id, second_id = (int(taken[3].split()[1]) for taken in (first, second))
    console.print(
        f"Started in the order {in_order(pausing.ops, lambda op: op.start_ms)}; resumed in the order "
        f"{in_order(pausing.ops, lambda op: op.pauses[0][2])}; done in the order "
        f"{in_order(pausing.ops, lambda op: op.done_ms)}. The replies for {first_id} and {second_id} were both "
        f"due at {first[0]} ms; {first_id}'s timer event was added first, so {first_id} resumed at {first[2]} ms "
        f"and {second_id} at {second[2]} ms."
    )

    snapshot_table = Table(title=f"At {at_ms} ms: what each of the {count} paused lookups keeps")
    snapshot_table.add_column("Order", justify="right", width=5)
    steps = Table(title="Order 42, step by step, with two impossible replies")
    steps.add_column("Step", width=12)
    for form in FORMS:
        snapshot_table.add_column(form.name, width=17)
        steps.add_column(form.name, width=17)
    snapshots = [batch.desk.most_paused[2] for batch in batches[PausingStore]]
    for order_id in snapshots[0]:
        snapshot_table.add_row(
            str(order_id), *(cell(form.name, snapshot[order_id]) for form, snapshot in zip(FORMS, snapshots))
        )
    for step, index, refusal in (
        ("Created", 0, None), ("Reply before start", None, 0), ("Paused", 1, None), ("Done", 2, None),
        ("Second reply", None, 1),
    ):
        steps.add_row(step, *(
            cell(form.name, walks[form.name][0][index]) if index is not None
            else f"rejected:\n{walks[form.name][1][refusal]}" for form in FORMS
        ))
    console.print(snapshot_table)
    console.print(steps)
    console.print(
        f"lookup_coroutine starts at line {def_line} (def). Line {yield_line}, the yield, holds its only "
        "YIELD_VALUE instruction (dis). Each rejected reply left the saved state, the outcome, and the work "
        "done unchanged (asserted). A start whose store call failed left the machine in START, not WAITING "
        "(asserted)."
    )
    console.print(
        f"Workers in the model: 1. Python threads running this lab: {threading.active_count()}. "
        f"Most lookups paused at once: {count}."
    )
    console.print(
        "\n[bold]Deterministic model.[/bold] Costs are invented inputs on a virtual clock; the store, the worker, "
        "and the scheduler are simulated. The saved states are read from this run's real generator frames, "
        "objects, and closures. Not measured: real elapsed time, memory use, a real orders store, the real cost "
        "of threads, or a real event loop."
    )

    kept = list(snapshots[0][first_id].values)
    console.print("\n[bold yellow]Key Architect Insight[/bold yellow]")
    console.print(
        f"One worker kept {count} lookups paused at once. Each was a resume point plus {len(kept)} saved values "
        f"({' and '.join(kept)}), not a thread of its own, and each carried on from its own state when its "
        "reply came, in all three forms."
    )
    console.print(
        "A pause point helps only if the awaited call lets go of the worker: with the same yield line, a store "
        f"call that held the worker moved the last done time from {pausing.last_done_ms} ms to "
        f"{blocking.last_done_ms} ms."
    )


if __name__ == "__main__":
    main()
