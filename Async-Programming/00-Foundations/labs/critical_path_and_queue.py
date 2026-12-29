r"""Critical paths, slot limits, and queue cost for order summaries.

Compares, on identical inputs:
1. three dependency shapes of the same four order-summary steps: a chain,
   dependent fan-out (the track's standard workload), and independent fan-out;
2. one summary and a batch of four run with 1, 2, 4, or 8 slots, where a step
   holds its slot for its whole cost, including its own wait for its service;
3. lookups arriving at two workers in a stable stream (with a burst) and in an
   overloaded stream, with Little's Law checked exactly on the stable one;
4. short lookups behind long packing plans: one shared line with one worker,
   the same line with two workers, and a separate lane for lookups.

Deterministic model on a virtual clock in milliseconds. Costs are invented
inputs from the standard order workload; nothing real is timed.

Run from the workspace root on Windows:
    .\.venv\Scripts\python.exe .\Async-Programming\00-Foundations\labs\critical_path_and_queue.py
"""

import itertools
from dataclasses import dataclass
from fractions import Fraction

from rich.console import Console
from rich.table import Table
from rich.text import Text

# The standard order summary. Each cost includes the step's own wait for its
# service: A = send 1 + wait 3 + check 1, B = 1 + 2 + 1, C = 1 + 4 + 1.
STEP_MS = {"A": 5, "B": 4, "C": 6, "D": 1}
STEP_NAMES = {"A": "lookup", "B": "stock", "C": "quote", "D": "summary"}

type Graph = dict[str, tuple[str, ...]]  # step -> the steps it needs
type Path = tuple[str, ...]

SHAPES: dict[str, Graph] = {
    "Chain": {"A": (), "B": ("A",), "C": ("B",), "D": ("C",)},
    "Dependent fan-out": {"A": (), "B": ("A",), "C": ("A",), "D": ("B", "C")},
    "Independent fan-out": {"A": (), "B": (), "C": (), "D": ("A", "B", "C")},
}
SUMMARY = SHAPES["Dependent fan-out"]
WHAT_IFS: tuple[tuple[str, dict[str, int]], ...] = (
    ("Costs as given", {}),
    ("B 2 ms faster", {"B": STEP_MS["B"] - 2}),
    ("B 3 ms slower", {"B": STEP_MS["B"] + 3}),
    ("C 3 ms faster", {"C": STEP_MS["C"] - 3}),
)
BATCH = 4
SLOT_COUNTS = (1, 2, 4, 8)
MAX_MS = 1_000

# Queue part: only step A, the lookup, arriving at a pool of workers.
WORKERS = 2
LOOKUP_MS = STEP_MS["A"]
PERIOD_MS = 50
STABLE_ARRIVALS = (0, 0, 0, 0, 15, 20, 25, 30, 35, 40)  # repeats every period
WINDOWS_MS = (50, 500, 5_000)
OVERLOAD_GAP_MS = 2
QUEUE_CAP = 10_000  # hard cap on lookups waiting (PLAN Section 14)

# Head-of-line blocking: two big packing plans (each one computes four
# standard 5 ms plans) reach a first-come-first-served line before 3 lookups.
PLAN_MS = 5
BIG_PLAN_MS = 4 * PLAN_MS
HOL_JOBS = (
    ("P1", 0, BIG_PLAN_MS), ("P2", 0, BIG_PLAN_MS),
    ("L1", 1, LOOKUP_MS), ("L2", 6, LOOKUP_MS), ("L3", 11, LOOKUP_MS),
)

READY, BLANK = "-", " "  # trace marks; a digit means "holds that slot"


def users(graph: Graph, step: str) -> list[str]:
    return [user for user, needs in graph.items() if step in needs]


def is_topological(graph: Graph, order: Path) -> bool:
    """True if the order lists every step once, each after all the steps it needs."""
    if sorted(order) != sorted(graph):
        return False
    place = {step: i for i, step in enumerate(order)}
    return all(place[need] < place[step] for step, needs in graph.items() for need in needs)


def valid_orders(graph: Graph) -> list[Path]:
    return [order for order in itertools.permutations(sorted(graph)) if is_topological(graph, order)]


def serial_ms(graph: Graph, order: Path, cost: dict[str, int]) -> int:
    """Elapsed time when the steps run one after another in this order."""
    if not is_topological(graph, order):
        raise ValueError(f"{' '.join(order)} runs a step before a step it needs")
    return sum(cost[step] for step in order)


@dataclass(frozen=True)
class Timing:
    earliest_start: int
    earliest_finish: int
    latest_start: int
    latest_finish: int

    @property
    def slack(self) -> int:
        return self.latest_start - self.earliest_start


def step_timings(graph: Graph, cost: dict[str, int]) -> dict[str, Timing]:
    """Forward pass for the earliest times, backward pass for the latest times."""
    order = valid_orders(graph)[0]
    es: dict[str, int] = {}
    ef: dict[str, int] = {}
    for step in order:
        es[step] = max((ef[need] for need in graph[step]), default=0)
        ef[step] = es[step] + cost[step]
    finish = max(ef.values())
    ls: dict[str, int] = {}
    lf: dict[str, int] = {}
    for step in reversed(order):
        lf[step] = min((ls[user] for user in users(graph, step)), default=finish)
        ls[step] = lf[step] - cost[step]
    return {step: Timing(es[step], ef[step], ls[step], lf[step]) for step in sorted(graph)}


def all_paths(graph: Graph) -> list[Path]:
    """Every path from a step that needs nothing to a step that nothing needs."""

    def ending_at(step: str) -> list[Path]:
        if not graph[step]:
            return [(step,)]
        return [path + (step,) for need in graph[step] for path in ending_at(need)]

    return sorted(path for step in graph if not users(graph, step) for path in ending_at(step))


def critical_paths(graph: Graph, cost: dict[str, int]) -> tuple[int, list[Path]]:
    length = {path: sum(cost[step] for step in path) for path in all_paths(graph)}
    longest = max(length.values())
    return longest, [path for path, ms in length.items() if ms == longest]


def check_graph(graph: Graph, cost: dict[str, int]) -> None:
    timings = step_timings(graph, cost)
    longest, critical = critical_paths(graph, cost)
    assert longest == max(t.earliest_finish for t in timings.values())
    on_a_critical_path = {step for path in critical for step in path}
    for step, t in timings.items():
        assert t.earliest_finish == t.earliest_start + cost[step]
        assert t.latest_finish == t.latest_start + cost[step]
        assert t.slack >= 0
        assert (t.slack == 0) == (step in on_a_critical_path)


@dataclass
class StepRun:
    request: int
    step: str
    cost: int
    ready_at: int | None = None
    start: int | None = None
    slot: int = 0
    trace: str = ""

    @property
    def done_at(self) -> int:
        assert self.start is not None
        return self.start + self.cost

    @property
    def finished_by(self) -> int | None:
        return None if self.start is None else self.start + self.cost


@dataclass
class PoolRun:
    slots: int
    rule: str
    steps: list[StepRun]

    @property
    def done_at(self) -> int:
        return max(st.done_at for st in self.steps)

    def column(self, ms: int) -> list[str]:
        return [st.trace[ms] for st in self.steps]

    @property
    def peak_queue(self) -> int:
        return max(self.column(ms).count(READY) for ms in range(self.done_at))

    @property
    def queued_ms(self) -> int:
        return sum(st.trace.count(READY) for st in self.steps)


def tails(graph: Graph, cost: dict[str, int]) -> dict[str, int]:
    """Longest path from the start of each step to the end of its request."""
    tail: dict[str, int] = {}
    for step in reversed(valid_orders(graph)[0]):
        tail[step] = cost[step] + max((tail[user] for user in users(graph, step)), default=0)
    return tail


# A free slot takes the waiting step with the smallest key.
RULES = {
    "ready longest": lambda st, tail: (st.ready_at, st.request, st.step),
    "longest path first": lambda st, tail: (-tail[st.step], st.ready_at, st.request, st.step),
}


def run_pool(graph: Graph, cost: dict[str, int], requests: int, slots: int,
             rule: str = "ready longest") -> PoolRun:
    """Advance a virtual clock 1 ms at a time. A step is ready once every step it
    needs is done; it then holds the lowest-numbered free slot for its whole cost."""
    tail = tails(graph, cost)
    assert 1 <= slots <= 9, "trace marks are single digits"
    run = PoolRun(slots, rule, [StepRun(r, s, cost[s]) for r in range(1, requests + 1) for s in sorted(graph)])
    find = {(st.request, st.step): st for st in run.steps}
    holder: list[StepRun | None] = [None] * slots
    now = 0
    while any(st.finished_by is None or st.finished_by > now for st in run.steps):
        assert now < MAX_MS, "the pool did not finish"
        for k, st in enumerate(holder):
            if st is not None and st.done_at == now:
                holder[k] = None
        for st in run.steps:
            needs = [find[st.request, need] for need in graph[st.step]]
            if st.ready_at is None and all(n.finished_by is not None and n.finished_by <= now for n in needs):
                st.ready_at = now
        waiting = [st for st in run.steps if st.ready_at is not None and st.start is None]
        for st in sorted(waiting, key=lambda st: RULES[rule](st, tail)):
            if None not in holder:
                break
            k = holder.index(None)
            holder[k], st.start, st.slot = st, now, k + 1
        for st in run.steps:
            if st.start is not None and st.start <= now < st.done_at:
                st.trace += str(st.slot)
            else:
                st.trace += READY if st.ready_at is not None and st.start is None else BLANK
        now += 1
    return run


def check_pool_run(run: PoolRun, graph: Graph, cost: dict[str, int], requests: int) -> None:
    find = {(st.request, st.step): st for st in run.steps}
    tail = tails(graph, cost)

    def line_order(st: StepRun) -> tuple[int, int, int, str]:
        # The printed rule, restated apart from RULES so that a wrong key there can't vouch for itself.
        path_ahead = tail[st.step] if run.rule == "longest path first" else 0
        return -path_ahead, st.ready_at, st.request, st.step

    for st in run.steps:
        assert st.ready_at is not None and st.start is not None
        needs_done = max((find[st.request, need].done_at for need in graph[st.step]), default=0)
        assert st.ready_at == needs_done, "a step became ready before or after its needs were done"
        assert st.trace[st.ready_at:st.start] == READY * (st.start - st.ready_at)
        assert st.trace[st.start:st.done_at] == str(st.slot) * st.cost, "a step did not hold one slot for its cost"
        assert sum(mark.isdigit() for mark in st.trace) == st.cost
    for ms in range(run.done_at):
        column = run.column(ms)
        held = [mark for mark in column if mark.isdigit()]
        assert len(held) == len(set(held)) <= run.slots, "two steps shared a slot"
        if READY in column:
            assert len(held) == run.slots, "a slot sat idle while a step was ready"
        starting = sorted((st for st in run.steps if st.start == ms), key=line_order)
        busy = {st.slot for st in run.steps if st.start < ms < st.done_at}
        free = [slot for slot in range(1, run.slots + 1) if slot not in busy]
        assert [st.slot for st in starting] == free[:len(starting)], "a step skipped a lower-numbered free slot"
    for st in run.steps:
        for other in run.steps:
            if other.ready_at <= st.start < other.start:  # other was still waiting when st took a slot
                assert line_order(st) < line_order(other), "the line was served out of order"
    work = requests * sum(cost.values())
    longest, _ = critical_paths(graph, cost)
    assert sum(mark.isdigit() for st in run.steps for mark in st.trace) == work
    assert run.done_at >= max(longest, Fraction(work, run.slots))
    # Any rule that never idles a slot while a step is ready meets this bound.
    assert run.done_at <= Fraction(work, run.slots) + (1 - Fraction(1, run.slots)) * longest


@dataclass(frozen=True)
class Served:
    name: str
    arrives: int
    service_ms: int
    starts: int
    worker: int

    @property
    def done(self) -> int:
        return self.starts + self.service_ms

    @property
    def queue_ms(self) -> int:
        return self.starts - self.arrives

    @property
    def response_ms(self) -> int:
        return self.done - self.arrives


def serve_fifo(jobs: list[tuple[str, int, int]], workers: int, first_worker: int = 1) -> list[Served]:
    """One line, first come first served. The job at the front takes the worker
    that is free first (the lowest-numbered one on a tie) and holds it until done."""
    free_at = [0] * workers
    served = []
    for name, arrives, service_ms in jobs:
        k = min(range(workers), key=lambda w: (max(free_at[w], arrives), w))
        starts = max(free_at[k], arrives)
        free_at[k] = starts + service_ms
        served.append(Served(name, arrives, service_ms, starts, first_worker + k))
    return served


def per_ms_counts(spans: list[tuple[int, int]], end: int) -> list[int]:
    """How many spans [begin, finish) cover each ms in [0, end)."""
    change = [0] * (end + 1)
    for begin, finish in spans:
        change[min(begin, end)] += 1
        change[min(finish, end)] -= 1
    return list(itertools.accumulate(change[:end]))


def check_queue(served: list[Served], workers: int) -> None:
    assert all(a.arrives <= b.arrives for a, b in itertools.pairwise(served))
    assert all(a.starts <= b.starts for a, b in itertools.pairwise(served)), "a later arrival overtook"
    for job in served:
        assert job.starts >= job.arrives
        assert job.response_ms == job.queue_ms + job.service_ms
    ids = sorted({job.worker for job in served})
    assert len(ids) <= workers
    for worker in ids:
        mine = [job for job in served if job.worker == worker]
        assert all(a.done <= b.starts for a, b in itertools.pairwise(mine)), "a worker took two jobs at once"
    end = max(job.done for job in served)
    busy = per_ms_counts([(job.starts, job.done) for job in served], end)
    free_ms_before = list(itertools.accumulate((count < workers for count in busy), initial=0))
    for job in served:
        assert free_ms_before[job.starts] == free_ms_before[job.arrives], "a job waited while a worker was free"


@dataclass(frozen=True)
class Window:
    window_ms: int
    arrived: int
    done: int
    area: int  # lookup-ms: the in-system count summed over every ms of the window
    response_sum: int  # over the lookups done by the end of the window

    @property
    def inside_at_end(self) -> int:
        return self.arrived - self.done

    @property
    def throughput(self) -> Fraction:
        return Fraction(self.done, self.window_ms)

    @property
    def mean_response(self) -> Fraction:
        return Fraction(self.response_sum, self.done)

    @property
    def mean_inside(self) -> Fraction:
        return Fraction(self.area, self.window_ms)


def window(served: list[Served], window_ms: int) -> Window:
    done = [job for job in served if job.done <= window_ms]
    inside = per_ms_counts([(job.arrives, job.done) for job in served], window_ms)
    return Window(window_ms, sum(job.arrives < window_ms for job in served), len(done),
                  sum(inside), sum(job.response_ms for job in done))


def fmt(value: Fraction | int, places: int = 2) -> str:
    value = Fraction(value)
    if value.denominator == 1:
        return f"{value.numerator:,}"
    return f"{float(value):,.{places}f}".rstrip("0").rstrip(".")


def trace_header(longest_ms: int) -> str:
    return "".join(f"{ms:<5}" for ms in range(0, longest_ms, 5)) + " ms"


def graph_section(console: Console) -> dict[str, int]:
    total = sum(STEP_MS.values())
    console.print("\n[bold]1. One summary: same four steps, three dependency shapes[/bold]")
    table = Table(title="When one summary is done (virtual ms)")
    for column, width in (("Shape", 19), ("Critical path", 8), ("Path ms", 4), ("Valid orders", 6),
                          ("1 slot", 6), ("2 slots", 7), ("4 slots", 7)):
        table.add_column(column, width=width, justify="left" if column in ("Shape", "Critical path") else "right")
    done: dict[str, dict[int, int]] = {}
    for name, graph in SHAPES.items():
        check_graph(graph, STEP_MS)
        longest, critical = critical_paths(graph, STEP_MS)
        orders = valid_orders(graph)
        assert all(serial_ms(graph, order, STEP_MS) == total for order in orders)
        runs = {slots: run_pool(graph, STEP_MS, 1, slots) for slots in (1, 2, 4)}
        for run in runs.values():
            check_pool_run(run, graph, STEP_MS, 1)
        done[name] = {slots: run.done_at for slots, run in runs.items()}
        assert done[name][1] == total, "one slot is serial time"
        assert done[name][4] == longest, "with enough slots the critical path decides"
        table.add_row(name, " ".join(critical[0]), str(longest), str(len(orders)),
                      *(str(done[name][slots]) for slots in (1, 2, 4)))
    console.print(table)
    a, b, c, d = (STEP_MS[step] for step in "ABCD")
    assert critical_paths(SHAPES["Chain"], STEP_MS)[0] == total
    assert critical_paths(SUMMARY, STEP_MS)[0] == a + max(b, c) + d
    assert critical_paths(SHAPES["Independent fan-out"], STEP_MS)[0] == max(a, b, c) + d

    orders = valid_orders(SUMMARY)
    assert len(orders) == 2 and all(order[0] == "A" and order[-1] == "D" for order in orders)
    bad: Path = ("B", "A", "C", "D")
    try:
        serial_ms(SUMMARY, bad, STEP_MS)
    except ValueError:
        rejected = True
    else:
        rejected = False
    assert rejected and not is_topological(SUMMARY, bad)
    cyclic = {**SUMMARY, "A": ("D",)}
    assert valid_orders(cyclic) == []
    console.print(
        f"Serial time = sum of the costs = {total} ms in every shape; one slot runs them one after another. "
        f"Valid orders for dependent fan-out: {', '.join(' '.join(o) for o in orders)}. "
        f"{' '.join(bad)} is rejected: B needs A. If A also needed D, the cycle "
        f"A -> B -> D -> A would leave {len(valid_orders(cyclic))} valid orders."
    )

    timings = step_timings(SUMMARY, STEP_MS)
    table = Table(title="Dependent fan-out with enough slots: earliest, latest, slack")
    for column, width in (("Step", 9), ("Needs", 5), ("ms", 2), ("Earliest start", 8), ("Earliest finish", 8),
                          ("Latest start", 6), ("Latest finish", 6), ("Slack", 5)):
        table.add_column(column, width=width, justify="left" if column in ("Step", "Needs") else "right")
    for step, t in timings.items():
        table.add_row(f"{step} {STEP_NAMES[step]}", " ".join(SUMMARY[step]) or "-", str(STEP_MS[step]),
                      str(t.earliest_start), str(t.earliest_finish), str(t.latest_start),
                      str(t.latest_finish), str(t.slack))
    console.print(table)

    table = Table(title="Change one cost (4 slots)")
    for column, width in (("Change", 14), ("A B C D ms", 7), ("Critical path", 8), ("Path ms", 4), ("Done at", 4)):
        table.add_column(column, width=width, justify="right" if column in ("Path ms", "Done at") else "left")
    what_if: dict[str, tuple[int, str]] = {}
    for label, change in WHAT_IFS:
        cost = STEP_MS | change
        check_graph(SUMMARY, cost)
        longest, critical = critical_paths(SUMMARY, cost)
        run = run_pool(SUMMARY, cost, 1, 4)
        check_pool_run(run, SUMMARY, cost, 1)
        assert run.done_at == longest
        what_if[label] = (longest, " ".join(critical[0]))
        table.add_row(label, " ".join(str(cost[s]) for s in "ABCD"), " ".join(critical[0]), str(longest),
                      str(run.done_at))
    console.print(table)
    base = what_if["Costs as given"][0]
    assert what_if["B 2 ms faster"][0] == base, "time inside the slack changes nothing"
    assert what_if["B 3 ms slower"][0] == base + 3 - timings["B"].slack
    assert base - what_if["C 3 ms faster"][0] == timings["B"].slack < 3, "the path moved to B"
    return {"b_slack": timings["B"].slack}


def pool_section(console: Console) -> dict[str, object]:
    longest, critical = critical_paths(SUMMARY, STEP_MS)
    per_summary = sum(STEP_MS.values())
    console.print("\n[bold]2. A pool of slots: one summary and a batch of four[/bold]")
    console.print(
        "Rule: a step holds one slot for its whole cost, its own wait included. A free slot takes "
        "the step that has been ready longest (ties: lower request number, then letter), and the "
        "lowest-numbered free slot goes first."
    )
    console.print("Key: digit = holds that slot, - = ready, but every slot is taken, "
                  "blank = still needs an unfinished step, or done.")
    runs = {(work, slots): run_pool(SUMMARY, STEP_MS, work, slots) for work in (1, BATCH) for slots in SLOT_COUNTS}
    for (work, slots), run in runs.items():
        check_pool_run(run, SUMMARY, STEP_MS, work)

    traced = {slots: runs[1, slots] for slots in (1, 2)}
    table = Table(title="One summary, step by step")
    table.add_column("Slots", width=5, justify="right")
    table.add_column("Step", width=9)
    table.add_column(trace_header(per_summary), no_wrap=True)
    table.add_column("Done at", width=4, justify="right")
    for slots, run in traced.items():
        for i, st in enumerate(run.steps):
            table.add_row(str(slots) if i == 0 else "", f"{st.step} {STEP_NAMES[st.step]}", Text(st.trace),
                          str(st.done_at), end_section=i == len(run.steps) - 1)
    console.print(table)

    table = Table(title="Pool runs: floor = max(path, W/N), W = slot-ms of work")
    for column, width in (("Work", 11), ("W", 3), ("Slots N", 5), ("W/N", 4), ("Path", 4), ("Floor", 5),
                          ("Done at", 4), ("Peak queue", 5), ("Queued step-ms", 7)):
        table.add_column(column, width=width, justify="left" if column == "Work" else "right")
    for (work, slots), run in runs.items():
        total_work = work * per_summary
        floor = max(longest, Fraction(total_work, slots))
        label = "1 summary" if work == 1 else f"{work} summaries"
        table.add_row(label if slots == SLOT_COUNTS[0] else "", str(total_work), str(slots),
                      fmt(Fraction(total_work, slots)), str(longest), fmt(floor), str(run.done_at),
                      str(run.peak_queue), str(run.queued_ms), end_section=slots == SLOT_COUNTS[-1])
    console.print(table)
    one = {slots: runs[1, slots].done_at for slots in SLOT_COUNTS}
    batch = {slots: runs[BATCH, slots].done_at for slots in SLOT_COUNTS}
    assert one[1] == per_summary and all(one[slots] == longest for slots in SLOT_COUNTS[1:])
    assert batch[1] == BATCH * per_summary and batch[SLOT_COUNTS[-1]] == longest
    assert all(a > b for a, b in itertools.pairwise(batch.values()))
    assert batch == {1: 64, 2: 33, 4: 18, 8: 12}, "the batch times no longer match the hand-checked traces"
    assert 2 * batch[8] > batch[4], "doubling slots from 4 to 8 halved the time: the path should be the floor"
    assert runs[1, 1].queued_ms > 0 and runs[1, 2].queued_ms == 0
    between = {slots: run_pool(SUMMARY, STEP_MS, BATCH, slots) for slots in range(5, SLOT_COUNTS[-1])}
    for run in between.values():
        check_pool_run(run, SUMMARY, STEP_MS, BATCH)
    assert len({run.done_at for run in between.values()}) == 1 and between[5].done_at > longest
    assert min(between) < Fraction(BATCH * per_summary, longest) < max(between), "the floor stops falling in 5-7"

    best = {slots: run_pool(SUMMARY, STEP_MS, BATCH, slots, "longest path first") for slots in (2, 4)}
    for slots, run in best.items():
        check_pool_run(run, SUMMARY, STEP_MS, BATCH)
        assert run.done_at == max(longest, Fraction(BATCH * per_summary, slots)) < batch[slots]
    console.print(
        f"Optional deep dive: if a free slot instead takes the step with the longest path still ahead "
        f"of it, four summaries are done at {best[2].done_at} ms with 2 slots and {best[4].done_at} "
        f"with 4, exactly on the floor. Every run here stays within W/N + (1 - 1/N) x path."
    )
    return {"one": one, "batch": batch, "critical": " ".join(critical[0]), "longest": longest,
            "batch_work": BATCH * per_summary, "c_queued": runs[1, 1].steps[2].trace.count(READY),
            "between": {slots: run.done_at for slots, run in between.items()}}


def queue_section(console: Console) -> dict[str, object]:
    horizon = WINDOWS_MS[-1]
    console.print(f"\n[bold]3. Lookups arriving over time at {WORKERS} workers, one line[/bold]")
    console.print(
        f"Each lookup holds a worker for S = {LOOKUP_MS} ms. Stable run: in every {PERIOD_MS} ms, "
        f"lookups arrive at {', '.join(map(str, STABLE_ARRIVALS))} ms (a burst, then spaced out). "
        f"Overloaded run: one lookup every {OVERLOAD_GAP_MS} ms. First come, first served; "
        "the worker free first takes the next lookup (lowest number on a tie)."
    )
    arrivals = [p * PERIOD_MS + t for p in range(horizon // PERIOD_MS) for t in STABLE_ARRIVALS]
    stable = serve_fifo([(str(i + 1), t, LOOKUP_MS) for i, t in enumerate(arrivals)], WORKERS)
    overload = serve_fifo(
        [(str(i + 1), t, LOOKUP_MS) for i, t in enumerate(range(0, horizon, OVERLOAD_GAP_MS))], WORKERS
    )
    check_queue(stable, WORKERS)
    check_queue(overload, WORKERS)

    first = [job for job in stable if job.arrives < PERIOD_MS]
    table = Table(title=f"Stable run, first {PERIOD_MS} ms: where each lookup's time went (ms)")
    for column, width in (("Lookup", 6), ("Arrives", 7), ("Starts", 6), ("Done", 4), ("Worker", 6),
                          ("Queue delay", 5), ("Operation delay", 9), ("Response", 8)):
        table.add_column(column, width=width, justify="right")
    for job in first:
        table.add_row(job.name, str(job.arrives), str(job.starts), str(job.done), str(job.worker),
                      str(job.queue_ms), str(job.service_ms), str(job.response_ms))
    console.print(table)

    w = window(stable, PERIOD_MS)
    lam = Fraction(w.arrived, PERIOD_MS)
    lam_over = Fraction(1, OVERLOAD_GAP_MS)
    rho, rho_over = lam * LOOKUP_MS / WORKERS, lam_over * LOOKUP_MS / WORKERS
    most = Fraction(WORKERS, LOOKUP_MS)  # the most lookups the workers can finish per ms
    waiting_area = sum(per_ms_counts([(job.arrives, job.starts) for job in stable], PERIOD_MS))
    serving_area = sum(per_ms_counts([(job.starts, job.done) for job in stable], PERIOD_MS))
    assert w.inside_at_end == 0 and w.done == w.arrived == len(first)
    assert w.area == w.response_sum, "the area under the in-system count must equal the summed responses"
    assert w.mean_inside == lam * w.mean_response
    assert waiting_area == sum(job.queue_ms for job in first)
    assert serving_area == sum(job.service_ms for job in first)
    assert Fraction(serving_area, PERIOD_MS) == rho * WORKERS, "busy workers on average = rho x N"
    console.print(f"Little's Law over these {PERIOD_MS} ms (the window starts and ends empty):")
    console.print(f"  lambda = {w.arrived} lookups / {PERIOD_MS} ms = {fmt(lam)} lookups/ms")
    console.print(f"  W = {w.response_sum} lookup-ms / {w.done} lookups = {fmt(w.mean_response)} ms "
                  "(mean response)")
    console.print(f"  L = {w.area} lookup-ms / {PERIOD_MS} ms = {fmt(w.mean_inside)} lookups (mean inside)")
    console.print(f"  lambda x W = {fmt(lam)} lookups/ms x {fmt(w.mean_response)} ms "
                  f"= {fmt(lam * w.mean_response)} lookups = L")
    console.print(f"  Of L: {fmt(Fraction(waiting_area, PERIOD_MS))} lookups waiting, "
                  f"{fmt(Fraction(serving_area, PERIOD_MS))} being served (= rho x N busy workers)")
    console.print(f"  rho = lambda x S / N = {fmt(lam)} x {LOOKUP_MS} / {WORKERS} = {fmt(rho)}; "
                  f"overloaded: {fmt(lam_over)} x {LOOKUP_MS} / {WORKERS} = {fmt(rho_over)}")

    table = Table(title="Stable versus overloaded, watched for longer")
    for column, width in (("Run", 10), ("Window ms", 6), ("Arrived", 7), ("Done", 5), ("Inside at end", 6),
                          ("Done per ms", 6), ("W ms", 6), ("L lookups", 7)):
        table.add_column(column, width=width, justify="left" if column == "Run" else "right")
    stats: dict[tuple[str, int], Window] = {}
    for label, served in (("Stable", stable), ("Overloaded", overload)):
        for i, window_ms in enumerate(WINDOWS_MS):
            s = stats[label, window_ms] = window(served, window_ms)
            finished = [job.response_ms for job in served if job.done <= window_ms]
            assert s.mean_response == Fraction(sum(finished), len(finished)), "W must average finished lookups only"
            time_inside = sum(min(job.done, window_ms) - job.arrives for job in served if job.arrives < window_ms)
            assert s.area == time_inside, "the area must equal the lookups' time inside the window"
            table.add_row(label if i == 0 else "", fmt(window_ms), fmt(s.arrived), fmt(s.done),
                          fmt(s.inside_at_end), fmt(s.throughput, 4), fmt(s.mean_response), fmt(s.mean_inside),
                          end_section=i == len(WINDOWS_MS) - 1)
    console.print(table)
    for window_ms in WINDOWS_MS:
        s = stats["Stable", window_ms]
        assert s.inside_at_end == 0 and s.throughput == lam
        assert (s.mean_inside, s.mean_response) == (w.mean_inside, w.mean_response)
        assert s.mean_inside == s.throughput * s.mean_response
    assert rho < 1 < rho_over
    growth = [stats["Overloaded", window_ms] for window_ms in WINDOWS_MS]
    assert all(a.inside_at_end < b.inside_at_end and a.mean_response < b.mean_response
               for a, b in itertools.pairwise(growth))
    assert all(s.throughput <= most for s in growth)
    assert abs(growth[-1].inside_at_end - (lam_over - most) * horizon) <= WORKERS
    assert all(a.queue_ms <= b.queue_ms for a, b in itertools.pairwise(overload))
    waiting = per_ms_counts([(job.arrives, job.starts) for job in overload], horizon)
    assert max(waiting) <= QUEUE_CAP, "the waiting line passed the hard cap"
    last = overload[-1]
    console.print(
        f"Overloaded: lookups arrive at {fmt(lam_over)} per ms, but {WORKERS} workers finish at most "
        f"N/S = {fmt(most)} per ms, so about {fmt(lam_over - most)} more lookups are inside every ms. "
        f"Lookup {fmt(int(last.name))} waited {fmt(last.queue_ms)} ms; at most {fmt(max(waiting))} "
        f"were waiting at once (hard cap {fmt(QUEUE_CAP)})."
    )
    burst = [job for job in first if job.queue_ms > 0]
    return {"rho": rho, "rho_over": rho_over, "most": most, "burst": burst, "end": growth[-1]}


def hol_section(console: Console) -> dict[str, object]:
    console.print("\n[bold]4. Head-of-line blocking: lookups behind big packing plans[/bold]")
    console.print(
        f"P1 and P2 are big packing plans ({BIG_PLAN_MS} ms of computing each) arriving at 0 ms; "
        f"lookups L1, L2, L3 ({LOOKUP_MS} ms each) arrive at "
        f"{', '.join(str(t) for name, t, _ in HOL_JOBS if name.startswith('L'))} ms. "
        "A lane is a separate line with its own worker."
    )
    plans = [job for job in HOL_JOBS if job[0].startswith("P")]
    lookups = [job for job in HOL_JOBS if job[0].startswith("L")]
    plan_lane, lookup_lane = serve_fifo(plans, 1), serve_fifo(lookups, 1, first_worker=2)
    check_queue(plan_lane, 1)
    check_queue(lookup_lane, 1)
    setups = {
        "1 worker, one line": (1, serve_fifo(list(HOL_JOBS), 1)),
        "2 workers, one line": (2, serve_fifo(list(HOL_JOBS), 2)),
        "2 workers, two lanes": (2, plan_lane + lookup_lane),
    }
    table = Table(title="Three lookups behind two big plans (ms)")
    for column, width in (("Setup", 20), ("Lookup queue delays", 10), ("Worst lookup response", 8),
                          ("Plan 2 wait", 6), ("All done", 4), ("Idle worker-ms", 9)):
        table.add_column(column, width=width, justify="left" if column == "Setup" else "right")
    result: dict[str, dict[str, object]] = {}
    for label, (workers, served) in setups.items():
        if "one line" in label:
            check_queue(served, workers)
        mine = [job for job in served if job.name.startswith("L")]
        all_done = max(job.done for job in served)
        result[label] = {
            "delays": [job.queue_ms for job in mine],
            "worst": max(job.response_ms for job in mine),
            "plan_2_wait": next(job.queue_ms for job in served if job.name == "P2"),
            "idle": workers * all_done - sum(job.service_ms for job in served),
        }
        r = result[label]
        table.add_row(label, ", ".join(map(str, r["delays"])), str(r["worst"]), str(r["plan_2_wait"]),
                      str(all_done), str(r["idle"]))
    console.print(table)
    one, two, lanes = result.values()
    shared = setups["1 worker, one line"][1]
    assert all(job.starts >= len(plans) * BIG_PLAN_MS for job in shared if job.name.startswith("L"))
    assert all(0 < d < e for d, e in zip(two["delays"], one["delays"])), "both workers held plans"
    assert lanes["delays"] == [0] * len(lookups) and lanes["worst"] == LOOKUP_MS
    assert lanes["plan_2_wait"] == BIG_PLAN_MS and lanes["idle"] > two["idle"]
    return result


def main() -> None:
    console = Console()
    console.print("[bold]Order summaries on a virtual clock: critical paths, slots, and queues[/bold]")
    console.print(
        "Steps (each cost includes the step's own wait for its service): "
        + ", ".join(f"{step} {STEP_NAMES[step]} {ms} ms" for step, ms in STEP_MS.items())
        + ". Standard shape: B and C need A; D needs B and C."
    )
    console.print(
        "[bold]Predict first:[/bold] (1) With plenty of slots, when is one summary done if B and C "
        "need A, and if they don't? Which steps decide? (2) With 1, 2, and 4 slots, when is one "
        "summary done, and does a batch of four finish twice as fast with 8 slots as with 4? "
        "(3) If lookups arrive faster than two workers can finish them, what happens to lookups "
        "finished per ms and to the number waiting?"
    )
    graph = graph_section(console)
    pool = pool_section(console)
    queue = queue_section(console)
    hol = hol_section(console)
    console.print(
        "\n[bold]Deterministic model.[/bold] Costs are invented inputs from the standard order "
        "workload. A step or lookup holds its slot or worker for its whole cost; starting, "
        "switching, and queueing cost nothing. Not measured: real elapsed time; real threads, "
        "pools, or services; services that slow down under load; random arrival times."
    )

    one, batch, between = pool["one"], pool["batch"], pool["between"]
    crossover = Fraction(pool["batch_work"], pool["longest"])
    burst, end = queue["burst"], queue["end"]
    shared, two, lanes = (hol[label] for label in hol)
    console.print("\n[bold yellow]Key Architect Insight[/bold yellow]")
    console.print(
        f"One summary: {one[1]} ms on 1 slot, {one[2]} on 2, still {one[4]} on 4 or 8. The critical "
        f"path {pool['critical']} is the floor; B's {graph['b_slack']} ms of slack is why a faster B "
        "changed nothing."
    )
    console.print(
        f"Four summaries (W = {pool['batch_work']} slot-ms): {batch[2]}, {batch[4]}, then {batch[8]} ms "
        f"on 2, 4, 8 slots, not {fmt(Fraction(batch[4], 2))}. The floor stops falling at N = "
        f"{pool['batch_work']}/{pool['longest']} = {fmt(crossover, 1)}, but this rule took "
        f"{between[min(between)]} ms on {min(between)} to {max(between)} slots and needed "
        f"{SLOT_COUNTS[-1]} to reach the path."
    )
    console.print(
        f"Queues: at rho {fmt(queue['rho'])} a burst still made {len(burst)} lookups wait "
        f"{burst[0].queue_ms} ms; at rho {fmt(queue['rho_over'])}, {fmt(end.inside_at_end)} were inside "
        f"after {fmt(end.window_ms)} ms while throughput stayed near N/S = {fmt(queue['most'])}/ms."
    )
    console.print(
        f"Head-of-line: lookups waited up to {max(shared['delays'])} ms behind big plans, "
        f"{max(two['delays'])} with a second worker, 0 in their own lane, at the cost of "
        f"{lanes['idle']} idle worker-ms."
    )


if __name__ == "__main__":
    main()
