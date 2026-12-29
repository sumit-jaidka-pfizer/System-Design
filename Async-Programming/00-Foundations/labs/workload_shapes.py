r"""Workload shapes: what shortens a batch depends on what each operation does.

Deterministic model on a virtual clock in 1 ms steps. Nothing real is timed.

Part 1 keeps the operation count (8) and each operation's time alone (10 ms)
fixed and changes one ratio, CPU work vs simulated I/O wait, across three
workload cards. Each card runs sequentially on one worker, overlapping waits on
one worker, and overlapping waits on four workers (each with its own core).
Every run reports its service, wait, and queue time and its floor: the lower
limit on the batch time, and which resource sets it.
Part 2 adds contention: a lock, two lock stripes, or a shared memory path.
Part 3 raises a start limit in front of a store that serves one request at a
time. Part 4 shows cooperative scheduling: one long CPU job, with and without
yields, sharing one worker with four lookups.

Run from the workspace root on Windows:
    .\.venv\Scripts\python.exe .\Async-Programming\00-Foundations\labs\workload_shapes.py
"""

from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction

from rich.console import Console
from rich.table import Table
from rich.text import Text

OPS = 8  # operations per card in Parts 1-3
SEND_MS = 1  # CPU: send a request
CHECK_MS = 1  # CPU: check a reply
OP_MS = 10  # each Part 1 card's operation alone: send + wait + the CPU work after the reply
CARD_WAIT_MS = {"Wait-dominated": 8, "Mixed": 5, "CPU-dominated": 2}
MANY_WORKERS = 4

LOCK_CARD_WAIT_MS = CARD_WAIT_MS["CPU-dominated"]
LOCK_HOLD_MS = 3  # update the shared stock ledger while holding its lock
SHORT_HOLD_MS = 1
LOCK_WORKERS = (1, 2, 3, 4, 8)
FIX_WORKERS = 4
MEMORY_SLOTS = 2
MEMORY_WORKERS = (1, 2, 4)

STORE_MS = 3  # the standard lookup's 3 ms at the orders store
STORE_SLOTS = 1  # the store serves one request at a time
START_LIMITS = (1, 2, 4, 8)

LOOKUPS = 4
LOOKUP_WAIT_MS = 3
PLAN_MS = 5
PLANS = 4  # one packing job = four 5 ms packing plans
YIELD_EVERY_MS = {"No yields": PLANS * PLAN_MS, "Yield per plan": PLAN_MS, "Yield every ms": 1}

MAX_MS = 200
WAITING, IN_LINE, DONE, AT_STORE = ".", "-", " ", "s"


@dataclass(frozen=True)
class Step:
    ms: int
    core: bool  # needs a worker, and so its core, while it runs
    holds: tuple[str, ...] = ()  # shared resources held for the whole step


def cpu(ms: int, *holds: str) -> Step:
    return Step(ms, True, holds)


def wait(ms: int) -> Step:
    """A reply is on its way. The dependency answers any number of requests at once."""
    return Step(ms, False)


def at_store(ms: int) -> Step:
    """Served by a store with limited slots. No worker is needed."""
    return Step(ms, False, ("store",))


type Card = tuple[Step, ...]


@dataclass
class Job:
    steps: Card
    at: int = 0
    phase: str = "line"  # line, served, waiting, done
    ends_ms: int = 0
    worker: int | None = None
    first_ms: int | None = None
    done_ms: int = 0
    trace: str = ""
    service_ms: int = 0
    wait_ms: int = 0
    queue_ms: Counter[str] = field(default_factory=Counter)
    blocked_by: str = ""

    @property
    def step(self) -> Step:
        return self.steps[self.at]

    @property
    def alone_ms(self) -> int:
        return sum(step.ms for step in self.steps)

    @property
    def queued_ms(self) -> int:
        return sum(self.queue_ms.values())


@dataclass(frozen=True)
class Setup:
    workers: int
    slots: dict[str, int] = field(default_factory=dict)
    sequential: bool = False  # a worker keeps its job, through its waits, until the job is done
    start_limit: int | None = None  # at most this many operations in progress


@dataclass
class Run:
    jobs: list[Job]
    setup: Setup
    batch_ms: int
    most_in_line: Counter[str]
    terms: dict[str, Fraction]

    @property
    def floor(self) -> Fraction:
        return max(self.terms.values())

    @property
    def set_by(self) -> list[str]:
        return [name for name, value in self.terms.items() if value == self.floor]

    @property
    def floor_label(self) -> str:
        value = self.floor
        number = str(value.numerator) if value.denominator == 1 else f"{float(value):.1f}"
        return f"{number} {', '.join(self.set_by)}"

    def total(self, attribute: str) -> int:
        return sum(getattr(job, attribute) for job in self.jobs)

    def queue(self, *reasons: str) -> int:
        return sum(job.queue_ms[reason] for job in self.jobs for reason in reasons)

    @property
    def in_progress_ms(self) -> int:
        return sum(job.done_ms - job.first_ms for job in self.jobs)

    @property
    def all_idle_ms(self) -> list[int]:
        """Milliseconds in which no worker ran anything."""
        return [ms for ms in range(self.batch_ms) if not any(job.trace[ms:ms + 1].isdigit() for job in self.jobs)]


def floor_terms(cards: list[Card], setup: Setup) -> dict[str, Fraction]:
    """Each term is a lower limit on the batch: total hold time on a resource / its slots."""
    alone = [sum(step.ms for step in card) for card in cards]
    worker_ms = sum(alone) if setup.sequential else sum(s.ms for card in cards for s in card if s.core)
    terms = {"cores": Fraction(worker_ms, setup.workers)}
    for name, slots in setup.slots.items():
        terms[name] = Fraction(sum(s.ms for card in cards for s in card if name in s.holds), slots)
    if setup.start_limit is not None:
        terms["limit"] = Fraction(sum(alone), setup.start_limit)
    terms["longest"] = Fraction(max(alone))
    return terms


def simulate(cards: list[Card], setup: Setup) -> Run:
    """Advance a virtual clock 1 ms at a time. Every job arrives at 0 ms, in the listed order.

    A job gives up its worker at the end of every step (unless the setup is sequential):
    if the next step is a wait, it starts waiting at once; otherwise it gets back in line.
    A free worker takes the job longest in line whose next step can start now.
    """
    jobs = [Job(card) for card in cards]
    line = list(jobs)
    on_worker: list[Job | None] = [None] * setup.workers
    in_use: Counter[str] = Counter()
    most_in_line: Counter[str] = Counter()
    now = 0
    while any(job.phase != "done" for job in jobs):
        assert now < MAX_MS, "the model did not finish"

        # 1. Steps that end now. Replies are handled before steps that ran on a worker (AP 0.2's tie-break).
        ending = [job for job in jobs if job.phase in ("served", "waiting") and job.ends_ms == now]
        for job in sorted(ending, key=lambda job: job.step.core):
            for name in job.step.holds:
                in_use[name] -= 1
            job.at += 1
            finished = job.at == len(job.steps)
            if job.worker is not None and (finished or not setup.sequential):
                on_worker[job.worker] = None
                job.worker = None
            if finished:
                job.phase, job.done_ms = "done", now
            elif job.step.core or job.step.holds:
                job.phase = "line"
                line.append(job)
            else:
                job.phase, job.ends_ms = "waiting", now + job.step.ms

        # 2. Scan the line from the front. A job whose next step cannot start keeps its place.
        in_progress = sum(job.first_ms is not None and job.phase != "done" for job in jobs)
        for job in list(line):
            step = job.step
            if job.first_ms is None and setup.start_limit is not None and in_progress >= setup.start_limit:
                job.blocked_by = "start"
            elif step.core and job.worker is None and None not in on_worker:
                job.blocked_by = "core"
            else:
                job.blocked_by = next((name for name in step.holds if in_use[name] >= setup.slots[name]), "")
            if job.blocked_by:
                continue
            line.remove(job)
            if step.core and job.worker is None:
                job.worker = on_worker.index(None)
                on_worker[job.worker] = job
            for name in step.holds:
                in_use[name] += 1
            if job.first_ms is None:
                job.first_ms = now
                in_progress += 1
            job.phase, job.ends_ms = "served", now + step.ms

        # 3. Record this millisecond.
        running = [job for job in jobs if job.phase == "served" and job.step.core]
        assert len({job.worker for job in running}) == len(running) <= setup.workers
        assert all(0 <= in_use[name] <= slots for name, slots in setup.slots.items())
        assert setup.start_limit is None or in_progress <= setup.start_limit
        for reason, count in Counter(job.blocked_by for job in line).items():
            most_in_line[reason] = max(most_in_line[reason], count)
        for job in jobs:
            if job.phase == "served":
                job.service_ms += 1
                job.trace += str(job.worker + 1) if job.step.core else AT_STORE
            elif job.phase == "waiting":
                job.wait_ms += 1
                job.trace += WAITING
            elif job.phase == "line":
                job.queue_ms[job.blocked_by] += 1
                job.trace += IN_LINE
            else:
                job.trace += DONE
        now += 1

    for job in jobs:
        job.trace = job.trace.rstrip(DONE)
        assert len(job.trace) == job.done_ms
        # Every millisecond of a job's elapsed time is service, wait, or queue, and nothing is counted twice.
        assert job.done_ms == job.service_ms + job.wait_ms + job.queued_ms
        assert job.service_ms == sum(step.ms for step in job.steps if step.core or step.holds)
        assert job.wait_ms == sum(step.ms for step in job.steps if not (step.core or step.holds))
    run = Run(jobs, setup, max(job.done_ms for job in jobs), most_in_line, floor_terms(cards, setup))
    assert run.batch_ms >= run.floor, "a batch finished below its floor"
    return run


def basic_card(wait_ms: int) -> Card:
    return (cpu(SEND_MS), wait(wait_ms), cpu(OP_MS - SEND_MS - wait_ms))


def lock_card(hold_ms: int, lock: str = "lock") -> Card:
    after_ms = OP_MS - SEND_MS - LOCK_CARD_WAIT_MS - hold_ms
    return (cpu(SEND_MS), wait(LOCK_CARD_WAIT_MS), cpu(hold_ms, lock), cpu(after_ms))


def memory_card() -> Card:
    cpu_after_ms = OP_MS - SEND_MS - LOCK_CARD_WAIT_MS
    return (cpu(SEND_MS, "memory"), wait(LOCK_CARD_WAIT_MS), cpu(cpu_after_ms, "memory"))


def lookup() -> Card:
    return (cpu(SEND_MS), wait(LOOKUP_WAIT_MS), cpu(CHECK_MS))


def store_lookup() -> Card:
    return (cpu(SEND_MS), at_store(STORE_MS), cpu(CHECK_MS))


def cpu_ms(card: Card) -> int:
    return sum(step.ms for step in card if step.core)


def run_part1() -> dict[str, dict[str, Run]]:
    ways = {
        "1 sequential": Setup(1, sequential=True),
        "1 overlapping": Setup(1),
        f"{MANY_WORKERS} overlapping": Setup(MANY_WORKERS),
    }
    results = {name: {way: simulate([basic_card(ms)] * OPS, setup) for way, setup in ways.items()}
               for name, ms in CARD_WAIT_MS.items()}
    for name, runs in results.items():
        card = basic_card(CARD_WAIT_MS[name])
        sequential, one, many = runs.values()
        # The strategies change only the time in line, never the work or the waits.
        assert len({(run.total("service_ms"), run.total("wait_ms")) for run in runs.values()}) == 1
        # A sequential worker is held through every wait, so all 80 ms count in its cores term.
        assert sequential.batch_ms == sequential.floor == OPS * OP_MS and sequential.set_by == ["cores"]
        assert one.terms["cores"] == OPS * cpu_ms(card)
        assert sequential.batch_ms > one.batch_ms > many.batch_ms
        assert one.queue("core") < sequential.queue("core") and many.queue("core") < one.queue("core")
    wait_heavy, mixed, cpu_heavy = (results[name] for name in CARD_WAIT_MS)
    many = f"{MANY_WORKERS} overlapping"
    # Overlap hides the waits, leaving the fixed cost: every send and check on one core. The worker
    # is idle only once all eight requests are out and before the first reply is back.
    one = wait_heavy["1 overlapping"]
    first_reply_ms = SEND_MS + CARD_WAIT_MS["Wait-dominated"]
    assert one.set_by == ["cores"] and one.all_idle_ms == list(range(OPS * SEND_MS, first_reply_ms))
    assert one.batch_ms == one.floor + len(one.all_idle_ms) and one.batch_ms * 4 < OPS * OP_MS
    for runs in (mixed, cpu_heavy):
        assert runs["1 overlapping"].batch_ms == runs["1 overlapping"].floor
    assert cpu_heavy[many].batch_ms * 3 < cpu_heavy["1 overlapping"].batch_ms
    # With four workers, the floor is not reached: once every operation has sent its request, all
    # workers sit idle until the first replies come back.
    sends_done_ms = OPS // MANY_WORKERS * SEND_MS
    for name, runs in (("Mixed", mixed), ("CPU-dominated", cpu_heavy)):
        run = runs[many]
        assert run.all_idle_ms == list(range(sends_done_ms, SEND_MS + CARD_WAIT_MS[name]))
        assert run.batch_ms > run.floor
    return results


def run_part2() -> dict[str, Run]:
    lock_slots = {"lock": 1}
    runs = {f"Lock {LOCK_HOLD_MS} ms|{n}": simulate([lock_card(LOCK_HOLD_MS)] * OPS, Setup(n, lock_slots))
            for n in LOCK_WORKERS}
    runs[f"Lock {SHORT_HOLD_MS} ms|{FIX_WORKERS}"] = simulate(
        [lock_card(SHORT_HOLD_MS)] * OPS, Setup(FIX_WORKERS, lock_slots))
    striped = [lock_card(LOCK_HOLD_MS, "stripe A" if i % 2 == 0 else "stripe B") for i in range(OPS)]
    runs[f"2 stripes|{FIX_WORKERS}"] = simulate(striped, Setup(FIX_WORKERS, {"stripe A": 1, "stripe B": 1}))
    for n in MEMORY_WORKERS:
        runs[f"Memory path|{n}"] = simulate([memory_card()] * OPS, Setup(n, {"memory": MEMORY_SLOTS}))

    lock = [runs[f"Lock {LOCK_HOLD_MS} ms|{n}"] for n in LOCK_WORKERS]
    lock_card_cpu_ms = OPS * cpu_ms(lock_card(LOCK_HOLD_MS))
    for n, run in zip(LOCK_WORKERS, lock):
        assert run.terms == {"cores": Fraction(lock_card_cpu_ms, n), "lock": OPS * LOCK_HOLD_MS, "longest": OP_MS}
    after_ms = OP_MS - SEND_MS - LOCK_CARD_WAIT_MS - LOCK_HOLD_MS
    # From 3 workers on, the lock sets the floor and more workers change nothing: the first update
    # cannot start before the first reply, and the last one is followed by its own compute.
    lock_limited_ms = SEND_MS + LOCK_CARD_WAIT_MS + OPS * LOCK_HOLD_MS + after_ms
    assert lock[0].batch_ms == lock[0].floor and lock[0].set_by == ["cores"]
    assert lock[1].batch_ms < lock[0].batch_ms and lock[1].set_by == ["cores"]
    for run in lock[2:]:
        assert run.set_by == ["lock"] and run.batch_ms == lock_limited_ms > run.floor
    assert lock[0].queue("lock") == 0 and lock[-1].queue("core") == 0
    assert lock[-1].queue("lock") > lock[1].queue("lock")
    short, stripes = runs[f"Lock {SHORT_HOLD_MS} ms|{FIX_WORKERS}"], runs[f"2 stripes|{FIX_WORKERS}"]
    assert stripes.batch_ms < short.batch_ms < lock[-1].batch_ms
    assert short.set_by == stripes.set_by == ["cores"]
    memory = [runs[f"Memory path|{n}"] for n in MEMORY_WORKERS]
    assert memory[0].batch_ms == memory[0].floor and memory[0].set_by == ["cores"]
    assert memory[1].batch_ms == memory[2].batch_ms == memory[2].floor and memory[2].set_by == ["memory"]
    assert memory[2].queue("core") == 0 < memory[2].queue("memory")
    return runs


def run_part3() -> dict[int, Run]:
    runs = {k: simulate([store_lookup()] * OPS, Setup(1, {"store": STORE_SLOTS}, start_limit=k))
            for k in START_LIMITS}
    first, *rest = runs.values()
    assert first.batch_ms == OPS * sum(step.ms for step in store_lookup()) and first.set_by == ["limit"]
    # Once the store is the bottleneck: the first send, then the store busy nonstop, then the last check.
    for run in rest:
        assert run.set_by == ["store"] and run.batch_ms == SEND_MS + OPS * STORE_MS + CHECK_MS
    in_store_line = [run.most_in_line["store"] for run in runs.values()]
    store_queue = [run.queue("store") for run in runs.values()]
    in_progress = [run.in_progress_ms for run in runs.values()]
    for series in (in_store_line, store_queue, in_progress):
        assert all(a < b for a, b in zip(series, series[1:])), series
    assert runs[START_LIMITS[-1]].queue("start") == 0
    return runs


def run_part4() -> dict[str, Run]:
    runs = {}
    for rule, chunk_ms in YIELD_EVERY_MS.items():
        packing = tuple(cpu(chunk_ms) for _ in range(PLANS * PLAN_MS // chunk_ms))
        runs[rule] = simulate([lookup()] * LOOKUPS + [packing], Setup(1))
    total_cpu_ms = LOOKUPS * (SEND_MS + CHECK_MS) + PLANS * PLAN_MS
    assert all(run.batch_ms == total_cpu_ms for run in runs.values())
    never, per_plan, every_ms = runs.values()
    sends_ms = LOOKUPS * SEND_MS
    # Without yields, every reply waits for the whole packing job; with a yield after each plan,
    # the replies wait only for the first plan.
    for run, held_ms in ((never, PLANS * PLAN_MS), (per_plan, PLAN_MS)):
        assert [job.done_ms for job in run.jobs[:LOOKUPS]] == [
            sends_ms + held_ms + i * CHECK_MS for i in range(1, LOOKUPS + 1)]
    # Yielding every ms: each reply waits at most for one packing ms and the checks ahead of it.
    assert [job.done_ms for job in every_ms.jobs[:LOOKUPS]] == [6, 7, 9, 10]
    assert [len(run.jobs[-1].steps) - 1 for run in runs.values()] == [0, PLANS - 1, PLANS * PLAN_MS - 1]
    assert never.jobs[-1].done_ms < per_plan.jobs[-1].done_ms == every_ms.jobs[-1].done_ms == total_cpu_ms
    return runs


def part1_table(results: dict[str, dict[str, Run]]) -> Table:
    table = Table(title=f"Part 1: one ratio changes; {OPS} operations, {OP_MS} ms each alone")
    for column, width in (("Card", 14), ("Workers", 13), ("Batch", 5), ("Floor", 9),
                          ("Service", 7), ("Wait", 4), ("Queue", 5)):
        table.add_column(column, width=width, justify="left" if column in ("Card", "Workers", "Floor") else "right")
    for name, runs in results.items():
        for number, (way, run) in enumerate(runs.items()):
            table.add_row(name if number == 0 else "", way, str(run.batch_ms), run.floor_label,
                          str(run.total("service_ms")), str(run.total("wait_ms")), str(run.total("queued_ms")),
                          end_section=number == len(runs) - 1)
    return table


def part2_table(runs: dict[str, Run]) -> Table:
    table = Table(title="Part 2: contention on the CPU-dominated card")
    for column, width in (("Card", 11), ("Workers", 7), ("Batch", 5), ("Floor", 9),
                          ("Queue: core", 6), ("Queue: shared", 6)):
        table.add_column(column, width=width, justify="left" if column in ("Card", "Floor") else "right")
    previous = ""
    for key, run in runs.items():
        card, workers = key.split("|")
        if previous and card.split()[0] != previous.split()[0]:
            table.add_section()
        table.add_row(card if card != previous else "", workers, str(run.batch_ms), run.floor_label,
                      str(run.queue("core")), str(run.queue("lock", "stripe A", "stripe B", "memory")))
        previous = card
    return table


def part3_table(runs: dict[int, Run]) -> Table:
    table = Table(title="Part 3: start limit K before a one-at-a-time store")
    for column, width in (("K", 3), ("Batch", 5), ("Floor", 8), ("Most in store line", 7),
                          ("Queue: start", 6), ("Queue: store", 6), ("Queue: core", 6), ("In progress", 8)):
        table.add_column(column, width=width, justify="left" if column == "Floor" else "right")
    for k, run in runs.items():
        table.add_row(str(k), str(run.batch_ms), run.floor_label, str(run.most_in_line["store"]),
                      str(run.queue("start")), str(run.queue("store")), str(run.queue("core")),
                      str(run.in_progress_ms))
    return table


def part4_tables(runs: dict[str, Run]) -> tuple[Table, Table]:
    longest_ms = max(run.batch_ms for run in runs.values())
    traces = Table(title=f"Part 4: one worker, {LOOKUPS} lookups, then one packing job")
    traces.add_column("Rule", width=14)
    traces.add_column("Job", width=3)
    traces.add_column("".join(f"{ms:<5}" for ms in range(0, longest_ms, 5)) + " ms", no_wrap=True)
    traces.add_column("Done at", justify="right")
    names = [f"L{i}" for i in range(1, LOOKUPS + 1)] + ["P"]
    for rule, run in runs.items():
        for number, (name, job) in enumerate(zip(names, run.jobs)):
            traces.add_row(rule if number == 0 else "", name, Text(job.trace), str(job.done_ms),
                           end_section=number == len(run.jobs) - 1)
    summary = Table(title="What the yields changed (virtual ms)")
    for column, width in (("Rule", 14), ("Yields", 6), ("Lookups done at", 14), ("Packing done", 7), ("Batch", 5)):
        summary.add_column(column, width=width, justify="left" if column in ("Rule", "Lookups done at") else "right")
    for rule, run in runs.items():
        summary.add_row(rule, str(len(run.jobs[-1].steps) - 1),
                        ", ".join(str(job.done_ms) for job in run.jobs[:LOOKUPS]),
                        str(run.jobs[-1].done_ms), str(run.batch_ms))
    return traces, summary


def main() -> None:
    console = Console()
    part1, part2, part3, part4 = run_part1(), run_part2(), run_part3(), run_part4()
    serial_ms = OPS * OP_MS

    console.print("[bold]Workload shapes: what shortens a batch, on a virtual clock[/bold]")
    console.print(f"Part 1 cards: {OPS} operations each, all ready at 0 ms, each {OP_MS} ms alone, "
                  f"so {serial_ms} ms one at a time. Per operation, in ms:")
    for name, wait_ms in CARD_WAIT_MS.items():
        card = basic_card(wait_ms)
        console.print(f"  {name + ':':16}send {SEND_MS}, wait {wait_ms}, then CPU {card[-1].ms} "
                      f"(CPU {cpu_ms(card)}, wait {wait_ms})")
    console.print(
        f"Part 2: the CPU-dominated card, but the first {LOCK_HOLD_MS} CPU ms after the reply update a "
        f"shared stock ledger while holding its lock (one job at a time). Fixes: a {SHORT_HOLD_MS} ms hold "
        f"(the rest of the work moved outside the lock), or two stripes (odd jobs use lock A, even jobs "
        f"lock B). Memory path: every CPU ms needs 1 of {MEMORY_SLOTS} memory-path slots."
    )
    console.print(
        f"Part 3: standard lookups (send {SEND_MS}, store {STORE_MS}, check {CHECK_MS}) on one worker; the "
        f"store serves {STORE_SLOTS} request at a time; at most K lookups in progress."
    )
    console.print(
        f"Part 4: one worker; {LOOKUPS} lookups (send {SEND_MS}, wait {LOOKUP_WAIT_MS}, check {CHECK_MS}) "
        f"first in line, then a packing job of {PLANS} plans x {PLAN_MS} ms."
    )
    console.print(
        "Rules: sequential = a worker keeps its job, through its waits, until the job is done. Overlap = a "
        "job gives up its worker at the end of every step; a free worker takes the job longest in line "
        "whose next step can start now. A reply that arrives as a step ends gets in line first."
    )
    console.print(
        "Service = ms being served (on a core, or at the store). Wait = ms waiting for a reply that needs "
        "nothing here. Queue = ms in line. Floor = the batch's lower limit in ms, then the term that "
        "sets it."
    )
    console.print(
        f"[bold]Predict first:[/bold] every card takes {serial_ms} ms one at a time. What does one worker "
        f"that overlaps waits give on each card, and what do {MANY_WORKERS} such workers give? With the "
        f"lock, do {LOCK_WORKERS[-1]} workers beat {FIX_WORKERS}? At the store, does K = {START_LIMITS[-1]} "
        f"beat K = {START_LIMITS[1]}? Does yielding change when the lookups finish, or when the batch "
        "does?\n"
    )
    console.print(part1_table(part1))
    console.print(part2_table(part2))
    console.print("Queue: shared = ms in line for the lock, a stripe, or the memory path.")
    console.print(part3_table(part3))
    console.print(
        "Queue: start = ms a lookup waited to start, because K were already in progress. In progress "
        "= ms summed over lookups, from each one's first step until it is done.\n"
    )

    console.print(
        "Key: 1 = running on the worker, . = waiting for a reply, - = in line (ready, but the worker is "
        "busy; here that includes the time before a job's first step), blank = done."
    )
    traces, summary = part4_tables(part4)
    console.print(traces)
    console.print(summary)

    console.print(
        "\n[bold]Deterministic model.[/bold] Costs are invented inputs on a virtual clock. Each worker has "
        "its own core; switching and yielding cost nothing; a wait needs no shared resource; the memory "
        f"path is a {MEMORY_SLOTS}-slot simplification. Not measured: real elapsed time, real cores, caches, "
        "or memory bandwidth, a real lock or store, or the cost of switching."
    )

    console.print("\n[bold yellow]Key Architect Insight[/bold yellow]")
    one = [runs["1 overlapping"].batch_ms for runs in part1.values()]
    cpu_many = part1["CPU-dominated"][f"{MANY_WORKERS} overlapping"].batch_ms
    console.print(
        f"Every card is {serial_ms} ms of serial work. One worker that overlaps waits gave "
        f"{one[0]}, {one[1]}, and {one[2]} ms: it hides waits but still runs every CPU ms. Only more "
        f"cores ({MANY_WORKERS}) took the CPU-dominated card to {cpu_many} ms."
    )
    lock_runs = {n: part2[f"Lock {LOCK_HOLD_MS} ms|{n}"] for n in LOCK_WORKERS}
    flat = [n for n, run in lock_runs.items() if run.set_by == ["lock"]]
    console.print(
        f"With a {LOCK_HOLD_MS} ms lock hold, {flat[0]} to {flat[-1]} workers all took "
        f"{lock_runs[flat[-1]].batch_ms} ms. A {SHORT_HOLD_MS} ms hold "
        f"({part2[f'Lock {SHORT_HOLD_MS} ms|{FIX_WORKERS}'].batch_ms} ms) or two stripes "
        f"({part2[f'2 stripes|{FIX_WORKERS}'].batch_ms} ms) beat adding workers."
    )
    k_low, k_high = START_LIMITS[1], START_LIMITS[-1]
    console.print(
        f"At the store, K = {k_low} to {k_high} all took {part3[k_high].batch_ms} ms, while the most "
        f"lookups in the store's line grew from {part3[k_low].most_in_line['store']} to "
        f"{part3[k_high].most_in_line['store']}: more contention, no progress."
    )
    last = [max(job.done_ms for job in run.jobs[:LOOKUPS]) for run in part4.values()]
    console.print(
        f"Yielding every ms finished the last lookup at {last[2]} ms instead of {last[0]} ms; the batch "
        f"stayed {part4['No yields'].batch_ms} ms."
    )


if __name__ == "__main__":
    main()
