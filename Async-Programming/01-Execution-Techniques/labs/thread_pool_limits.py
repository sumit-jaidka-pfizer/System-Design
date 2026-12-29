r"""Thread pools versus one thread per job, for blocking order lookups.

Compares, on identical inputs and identical completion criteria:
1. Deterministic model: 16 blocking order lookups (step A of the standard
   order workload: send 1 ms, wait for the orders store 3 ms, check 1 ms) run
   by 1 thread, a pool of 4, a pool sized with Little's Law (7), and one
   thread per lookup ("per job", which the model only counts). The machine
   has 4 cores and the orders store serves at most 4 requests at once. The
   same rules then run 1,000 lookups, where "per job" means 1,000 threads
   that exist only as a count in the model.
2. Deterministic model: an OS scheduler sharing one core among two CPU-bound
   threads (standard 5 ms packing plans) and one thread blocked on a store
   reply, with a time slice of 1 ms, 2 ms, or none, and a stated switch cost.
3. Deterministic model: four threads on four cores, with and without a
   global interpreter lock (GIL), for lookups and for packing plans.
4. Local observation (real threads on this host): ThreadPoolExecutor with
   max_workers=4 versus 16 threading.Thread objects, both running the same 16
   jobs that block in time.sleep(0.05); then what shutdown() refuses and
   cancels. Only counts and states are asserted, never timings.

Run from the workspace root on Windows:
    .\.venv\Scripts\python.exe .\Async-Programming\01-Execution-Techniques\labs\thread_pool_limits.py
"""

import math
import os
import platform
import sys
import sysconfig
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from fractions import Fraction

from rich.console import Console
from rich.table import Table
from rich.text import Text

# ---- Part 1 and 3: the machine and the workload (virtual ms) ----
CORES = 4
SEND_MS, STORE_MS, CHECK_MS = 1, 3, 1
PLAN_MS = 5  # the standard packing plan: compute only
type Steps = tuple[tuple[str, int], ...]  # ("cpu", ms) needs a core; ("store", ms) needs a store slot
LOOKUP: Steps = (("cpu", SEND_MS), ("store", STORE_MS), ("cpu", CHECK_MS))
PACKING_PLAN: Steps = (("cpu", PLAN_MS),)
STORE_SLOTS = 4
JOBS = 16
BIG_JOBS = 1_000
PER_JOB = None  # pool size meaning "start one new thread for every job"
MAX_MS = 20_000

HOLD_MS = sum(ms for _, ms in LOOKUP)  # a blocking lookup holds its thread for its whole time
STORE_RATE = Fraction(STORE_SLOTS, STORE_MS)  # most lookups per ms the store can finish
SIZED = math.ceil(STORE_RATE * HOLD_MS)  # Little's Law: threads busy = rate x time each holds one
POOLS: tuple[tuple[str, int | None], ...] = (
    ("1 thread", 1), ("Pool of 4", 4), (f"Pool of {SIZED}", SIZED), ("Per job", PER_JOB),
)

# ---- Part 2: one core, time slices (trace columns are half a ms) ----
TICKS_PER_MS = 2
SWITCH_TICKS = 1  # 0.5 ms per context switch: a model input, made large so it shows
PLAN_TICKS = PLAN_MS * TICKS_PER_MS
L_WAKE_TICKS = 1 * TICKS_PER_MS  # the lookup thread's store reply arrives at 1 ms
L_CHECK_TICKS = CHECK_MS * TICKS_PER_MS
SLICES: tuple[tuple[str, int | None], ...] = (("1 ms", 2), ("2 ms", 4), ("None", None))

# ---- Part 4: real threads (local observation) ----
REAL_JOBS = 16
REAL_POOL = 4
REAL_SLEEP_S = 0.05
REAL_THREAD_CAP = 32  # hard cap on real threads this lab may start at once
BARRIER_TIMEOUT_S = 10.0  # generous: only a stuck run, not a busy host, should break a barrier

RUNNING, READY, BLOCKED, SWITCHING, NONE = "1", "-", ".", "s", " "


# ======================================================================
# Part 1 and 3 model: threads, a work queue, cores, a store, an optional GIL
# ======================================================================
@dataclass
class ModelThread:
    tid: int
    job: int | None = None
    stage: int = 0
    left_ms: int = 0


@dataclass
class PoolRun:
    label: str
    jobs: int
    pool: int | None
    gil: bool
    threads_created: int = 0
    most_active: int = 0
    most_running: int = 0
    queue_most: int = 0
    queue_area: int = 0  # sum over ms of the work queue's length
    ready_most: int = 0  # most threads ready for a core but with no core free
    store_most: int = 0
    store_line_most: int = 0
    store_line_area: int = 0  # thread-ms spent blocked in the store's line
    line_joined: list[int] = field(default_factory=list)  # job IDs, in the order they joined the store's line
    store_admitted: list[int] = field(default_factory=list)  # job IDs, in the order they got a store slot
    done_at: dict[int, int] = field(default_factory=dict)

    @property
    def batch_ms(self) -> int:
        return max(self.done_at.values())

    @property
    def queue_mean(self) -> Fraction:
        return Fraction(self.queue_area, self.batch_ms)


def simulate(label: str, jobs: int, steps: Steps, pool: int | None, cores: int = CORES,
             store_slots: int | None = STORE_SLOTS, gil: bool = False) -> PoolRun:
    """Advance a virtual clock 1 ms at a time.

    Every job is submitted at 0 ms into one FIFO work queue. A free pool thread
    (or, with pool=None, a brand-new thread) takes the oldest job. A thread with
    a CPU step waits in the OS scheduler's FIFO line for a core, then keeps the
    core until the step ends. A thread with a store step is blocked: it uses no
    core, holds a store slot, or waits in the store's FIFO line if every slot is
    taken. With gil=True, at most one thread runs a CPU step at a time; waiting
    releases the GIL. A store reply and a finished CPU step in the same ms are
    handled in that order.
    """
    assert steps[0][0] == "cpu"
    run = PoolRun(label, jobs, pool, gil)
    work_queue = deque(range(jobs))
    threads: list[ModelThread] = []
    idle: deque[ModelThread] = deque()
    cpu_ready: deque[ModelThread] = deque()
    running: list[ModelThread] = []
    store_line: deque[ModelThread] = deque()
    in_store: list[ModelThread] = []
    max_running = 1 if gil else cores

    def advance(th: ModelThread, now_ms: int) -> None:
        th.stage += 1
        if th.stage == len(steps):
            assert th.job is not None and th.job not in run.done_at, "a job finished twice"
            run.done_at[th.job] = now_ms
            th.job = None
            if pool is not PER_JOB:
                idle.append(th)  # a pool thread goes back for the next job; a per-job thread ends
            return
        kind, th.left_ms = steps[th.stage]
        if kind == "cpu":
            cpu_ready.append(th)
        else:
            store_line.append(th)
            run.line_joined.append(th.job)

    now = 0
    while len(run.done_at) < jobs:
        assert now < MAX_MS, "the model did not finish"
        while store_line and (store_slots is None or len(in_store) < store_slots):
            in_store.append(store_line.popleft())
            run.store_admitted.append(in_store[-1].job)
        while work_queue:
            if idle:
                th = idle.popleft()
            elif pool is PER_JOB or len(threads) < pool:
                th = ModelThread(len(threads))
                threads.append(th)
            else:
                break
            th.job, th.stage, th.left_ms = work_queue.popleft(), 0, steps[0][1]
            cpu_ready.append(th)
        while cpu_ready and len(running) < max_running:
            running.append(cpu_ready.popleft())

        active = sum(th.job is not None for th in threads)
        assert pool is PER_JOB or len(threads) <= pool
        assert len(running) <= min(cores, max_running)
        assert store_slots is None or len(in_store) <= store_slots
        run.most_active = max(run.most_active, active)
        run.most_running = max(run.most_running, len(running))
        run.queue_most = max(run.queue_most, len(work_queue))
        run.queue_area += len(work_queue)
        run.ready_most = max(run.ready_most, len(cpu_ready))
        run.store_most = max(run.store_most, len(in_store))
        run.store_line_most = max(run.store_line_most, len(store_line))
        run.store_line_area += len(store_line)

        for th in in_store + running:
            th.left_ms -= 1
        for th in [th for th in in_store if th.left_ms == 0]:
            in_store.remove(th)
            advance(th, now + 1)
        for th in [th for th in running if th.left_ms == 0]:
            running.remove(th)
            advance(th, now + 1)
        now += 1
    run.threads_created = len(threads)
    return run


def check_pool_run(run: PoolRun, steps: Steps, store_slots: int | None, cores: int = CORES) -> None:
    assert sorted(run.done_at) == list(range(run.jobs)), "every job must finish exactly once"
    expected_threads = run.jobs if run.pool is PER_JOB else min(run.pool, run.jobs)
    assert run.threads_created == expected_threads
    assert run.most_active <= expected_threads
    cpu_ms = sum(ms for kind, ms in steps if kind == "cpu")
    store_ms = sum(ms for kind, ms in steps if kind == "store")
    hold_ms = cpu_ms + store_ms
    floors = [hold_ms, math.ceil(run.jobs * cpu_ms / (1 if run.gil else cores))]
    floors.append(math.ceil(run.jobs * hold_ms / expected_threads))
    if store_slots is not None and store_ms:
        floors.append(steps[0][1] + math.ceil(run.jobs * store_ms / store_slots) + steps[-1][1])
    assert run.batch_ms >= max(floors), "no schedule beats its floor"
    assert run.store_admitted == run.line_joined, "the store serves its line first come, first served"


# ======================================================================
# Part 2 model: one core, an OS scheduler with time slices
# ======================================================================
@dataclass
class SliceThread:
    name: str
    cpu_ticks: int
    wake_tick: int = 0
    done_tick: int | None = None
    trace: str = ""


@dataclass
class SliceRun:
    label: str
    threads: list[SliceThread]
    switches: int = 0
    switch_ticks: int = 0
    run_ticks: int = 0

    @property
    def end_tick(self) -> int:
        return max(th.done_tick for th in self.threads if th.done_tick is not None)


def simulate_slices(label: str, slice_ticks: int | None) -> SliceRun:
    """One core, a FIFO line of ready threads, half-ms ticks.

    The running thread keeps the core until it finishes or its time slice
    ends while another thread is ready; then it goes to the back of the ready
    queue (behind a thread that woke at that same moment). Whenever the core
    changes to a different thread, it first spends SWITCH_TICKS switching.
    A blocked thread uses no core until its reply arrives.
    """
    threads = [SliceThread("P1", PLAN_TICKS), SliceThread("P2", PLAN_TICKS),
               SliceThread("L", L_CHECK_TICKS, wake_tick=L_WAKE_TICKS)]
    run = SliceRun(label, threads)
    left = {th.name: th.cpu_ticks for th in threads}
    ready: deque[SliceThread] = deque(th for th in threads if th.wake_tick == 0)
    current: SliceThread | None = None
    last_ran: SliceThread | None = None
    switching_to: SliceThread | None = None
    switch_left = used = 0
    tick = 0
    while any(th.done_tick is None for th in threads):
        assert tick < 1_000, "the slice model did not finish"
        for th in threads:
            if th.wake_tick == tick and th.wake_tick > 0:
                ready.append(th)
        if current is not None and slice_ticks is not None and used >= slice_ticks and ready:
            ready.append(current)  # preempted: back of the line
            last_ran, current = current, None
        if current is None and switching_to is None and ready:
            nxt = ready.popleft()
            if last_ran is not None and last_ran is not nxt:
                switching_to, switch_left = nxt, SWITCH_TICKS
                run.switches += 1
            else:
                current, used = nxt, 0
        for th in threads:
            if th.done_tick is not None:
                mark = NONE
            elif th is current:
                mark = RUNNING
            elif th is switching_to:
                mark = SWITCHING
            elif tick < th.wake_tick:
                mark = BLOCKED
            else:
                mark = READY
            th.trace += mark
        assert sum(th.trace[-1] in (RUNNING, SWITCHING) for th in threads) <= 1, "one core"
        if switching_to is not None:
            run.switch_ticks += 1
            switch_left -= 1
            if switch_left == 0:
                current, used, switching_to = switching_to, 0, None
        elif current is not None:
            run.run_ticks += 1
            left[current.name] -= 1
            used += 1
            if left[current.name] == 0:
                current.done_tick = tick + 1
                last_ran, current = current, None
        tick += 1
    assert run.run_ticks == sum(th.cpu_ticks for th in threads)
    assert run.end_tick == run.run_ticks + run.switch_ticks, "the core never idles in this model"
    return run


def ms(ticks: int) -> str:
    value = Fraction(ticks, TICKS_PER_MS)
    return str(value.numerator) if value.denominator == 1 else f"{float(value):.1f}"


# ======================================================================
# Part 4: real threads (local observation)
# ======================================================================
@dataclass
class RealShared:
    """State every job's thread can see, because threads share one process's memory."""
    lock: threading.Lock = field(default_factory=threading.Lock)
    active: int = 0
    most_active: int = 0
    names: set[str] = field(default_factory=set)
    finished: list[int] = field(default_factory=list)
    broken: int = 0


def blocking_lookup(order_id: int, shared: RealShared, barrier: threading.Barrier) -> int:
    with shared.lock:  # active += 1 is read, add, write: the lock keeps threads from mixing them
        shared.active += 1
        shared.most_active = max(shared.most_active, shared.active)
        shared.names.add(threading.current_thread().name)
    try:
        barrier.wait(timeout=BARRIER_TIMEOUT_S)  # every wave is active together, whatever the timing
    except threading.BrokenBarrierError:
        with shared.lock:
            shared.broken += 1
    time.sleep(REAL_SLEEP_S)  # the blocking call: the thread waits, using no core
    with shared.lock:
        shared.active -= 1
    shared.finished.append(order_id)  # one list object, seen by every thread
    return order_id


def real_pool_run() -> tuple[RealShared, int]:
    shared = RealShared()
    barrier = threading.Barrier(REAL_POOL)
    with ThreadPoolExecutor(max_workers=REAL_POOL) as pool:  # leaving the block calls shutdown(wait=True)
        futures = [pool.submit(blocking_lookup, i, shared, barrier) for i in range(REAL_JOBS)]
    assert [f.result() for f in futures] == list(range(REAL_JOBS))
    return shared, sum(f.done() for f in futures)


def real_per_job_run() -> tuple[RealShared, int]:
    shared = RealShared()
    barrier = threading.Barrier(REAL_JOBS)
    assert REAL_JOBS <= REAL_THREAD_CAP
    workers = [threading.Thread(target=blocking_lookup, args=(i, shared, barrier)) for i in range(REAL_JOBS)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    return shared, sum(not worker.is_alive() for worker in workers)


def real_shutdown_demo() -> dict[str, object]:
    """One worker; job 0 blocks until released. Close the pool while jobs 1-3 wait."""
    started, release = threading.Event(), threading.Event()
    ran: list[int] = []

    def job(i: int) -> int:
        ran.append(i)
        if i == 0:
            started.set()
            assert release.wait(timeout=BARRIER_TIMEOUT_S)
        return i

    pool = ThreadPoolExecutor(max_workers=1)
    futures = [pool.submit(job, i) for i in range(4)]
    assert started.wait(timeout=BARRIER_TIMEOUT_S)
    pool.shutdown(wait=False, cancel_futures=True)
    refused = ""
    try:
        pool.submit(job, 99)
    except RuntimeError as error:
        refused = str(error)
    release.set()
    pool.shutdown(wait=True)  # joins the worker thread
    return {
        "ran": ran, "refused": refused, "result0": futures[0].result(),
        "cancelled": [f.cancelled() for f in futures],
    }


# ======================================================================
# Output
# ======================================================================
def fmt(value: Fraction) -> str:
    return f"{float(value):.2f}".rstrip("0").rstrip(".")


def main() -> None:
    console = Console()
    console.print("[bold]Thread pools, time slices, and the GIL, on a virtual clock[/bold]")
    console.print(
        f"Part 1: {JOBS} blocking order lookups, all submitted at 0 ms. Each holds its thread "
        f"for send {SEND_MS} ms (needs a core), wait for the orders store {STORE_MS} ms (uses no core), "
        f"check {CHECK_MS} ms (needs a core): {HOLD_MS} ms. {CORES} cores; the store serves at most "
        f"{STORE_SLOTS} requests at once. Little's Law sizing: threads busy = "
        f"{STORE_SLOTS}/{STORE_MS} lookups per ms x {HOLD_MS} ms = {fmt(STORE_RATE * HOLD_MS)}, "
        f"so a pool of {SIZED}."
    )
    console.print(
        f"Part 2: one core shared by two {PLAN_MS} ms packing plans (P1, P2) and a lookup thread "
        f"(L) whose store reply arrives at 1 ms, then needs {CHECK_MS} ms of CPU. A switch costs "
        f"{ms(SWITCH_TICKS)} ms (a model input, not a real cost)."
    )
    console.print("Part 3: four threads on four cores, with and without a GIL.")
    console.print(
        "[bold]Predict first:[/bold] which finishes 16 lookups sooner, a pool of 4 or one "
        "thread per lookup, and where does each one's line form? With a 1 ms time slice instead "
        "of 2 ms, how many switches, and when is L's check done? With a GIL, do 4 threads finish "
        "4 packing plans sooner than 1 thread would?\n"
    )

    # ---- Part 1 ----
    small = {label: simulate(label, JOBS, LOOKUP, size) for label, size in POOLS}
    big = {label: simulate(label, BIG_JOBS, LOOKUP, size) for label, size in POOLS}
    for run in [*small.values(), *big.values()]:
        check_pool_run(run, LOOKUP, STORE_SLOTS)
    one, four, sized, per_job = small.values()
    assert one.batch_ms == JOBS * HOLD_MS and one.store_most == 1
    assert four.batch_ms == math.ceil(JOBS / 4) * HOLD_MS
    assert four.store_line_most == 0 and four.ready_most == 0  # 4 threads never outrun 4 slots or 4 cores
    tight_floor = SEND_MS + math.ceil(JOBS * STORE_MS / STORE_SLOTS) + CHECK_MS
    assert per_job.batch_ms == tight_floor, "per job keeps the store busy from 1 ms on"
    assert per_job.threads_created == per_job.most_active == JOBS and per_job.queue_most == 0
    assert per_job.store_line_most > sized.store_line_most and per_job.ready_most > 0
    assert sized.batch_ms < four.batch_ms
    b_one, b_four, b_sized, b_per_job = big.values()
    big_floor = SEND_MS + math.ceil(BIG_JOBS * STORE_MS / STORE_SLOTS) + CHECK_MS
    assert b_four.batch_ms == math.ceil(BIG_JOBS / 4) * HOLD_MS
    assert b_per_job.batch_ms == big_floor and b_per_job.threads_created == BIG_JOBS
    assert b_sized.batch_ms <= big_floor + HOLD_MS, "a pool of SIZED stays within one lookup of the floor"
    assert b_sized.store_line_most < STORE_SLOTS < b_per_job.store_line_most
    assert b_sized.threads_created == SIZED
    # exact values the note quotes
    assert four.queue_mean == 6 and per_job.ready_most == 12 and per_job.store_line_most == 8
    assert sized.batch_ms == 16 and b_sized.batch_ms == 754 and b_four.queue_most == 996
    assert b_per_job.store_line_most == 664 and b_per_job.store_line_area == 249_000

    t1 = Table(title=f"Part 1: {JOBS} lookups, threads and the work queue")
    for name, width in (("Run", 10), ("Threads created", 8), ("Most active", 6), ("Done", 4),
                        ("Work queue: most", 6), ("Work queue: mean", 6), ("Batch ms", 5)):
        t1.add_column(name, justify="left" if name == "Run" else "right", width=width)
    for label, run in small.items():
        t1.add_row(label, str(run.threads_created), str(run.most_active), str(len(run.done_at)),
                   str(run.queue_most), fmt(run.queue_mean), str(run.batch_ms))
    console.print(t1)

    t2 = Table(title=f"Part 1: {JOBS} lookups, where each line formed")
    for name, width in (("Run", 10), ("Work queue: most", 6), ("Ready, no core: most", 7),
                        ("Store in use: most", 6), ("Store line: most", 6), ("Thread-ms in store line", 9)):
        t2.add_column(name, justify="left" if name == "Run" else "right", width=width)
    for label, run in small.items():
        t2.add_row(label, str(run.queue_most), str(run.ready_most), str(run.store_most),
                   str(run.store_line_most), str(run.store_line_area))
    console.print(t2)

    t3 = Table(title=f"Part 1: the same rules, {BIG_JOBS:,} lookups")
    for name, width in (("Run", 10), ("Threads created", 8), ("Batch ms", 6), ("Work queue: most", 6),
                        ("Store line: most", 6), ("Thread-ms in store line", 9)):
        t3.add_column(name, justify="left" if name == "Run" else "right", width=width)
    for label, run in big.items():
        t3.add_row(label, f"{run.threads_created:,}", f"{run.batch_ms:,}", f"{run.queue_most:,}",
                   f"{run.store_line_most:,}", f"{run.store_line_area:,}")
    console.print(t3)
    console.print(
        f"Floor for {BIG_JOBS:,} lookups: first send {SEND_MS} + store {BIG_JOBS:,} x {STORE_MS} / "
        f"{STORE_SLOTS} + last check {CHECK_MS} = {big_floor:,} ms. \"Per job\" is a count: this lab "
        f"never starts more than {REAL_THREAD_CAP} real threads.\n"
    )

    # ---- Part 2 ----
    slices = {label: simulate_slices(label, size) for label, size in SLICES}
    s1, s2, s_none = slices.values()
    assert s1.switches > s2.switches > s_none.switches
    assert s1.end_tick > s2.end_tick > s_none.end_tick
    l_done = {label: next(th.done_tick for th in run.threads if th.name == "L") for label, run in slices.items()}
    assert l_done["1 ms"] < l_done["2 ms"] < l_done["None"]
    l_ready = {label: next(th.trace.count(READY) for th in run.threads if th.name == "L")
               for label, run in slices.items()}
    # exact values the note quotes (ticks are half a ms)
    assert [run.switches for run in slices.values()] == [10, 6, 2]
    assert [run.switch_ticks for run in slices.values()] == [10, 6, 2]
    assert [run.end_tick for run in slices.values()] == [32, 28, 24]
    assert list(l_done.values()) == [8, 12, 24] and list(l_ready.values()) == [3, 7, 19]
    for run in slices.values():
        l_trace = next(th.trace for th in run.threads if th.name == "L")
        assert l_trace[:L_WAKE_TICKS] == BLOCKED * L_WAKE_TICKS, "a blocked thread uses no core"
    console.print(
        "Key: 1 = on the core, s = the core is switching to this thread, - = ready, no core, "
        ". = blocked (uses no core), blank = done. One column = 0.5 ms."
    )
    width = max(run.end_tick for run in slices.values())
    axis = "".join(f"{m:<{TICKS_PER_MS * 2}}" for m in range(0, width // TICKS_PER_MS + 1, 2))
    t4 = Table(title="Part 2: one core, three time slices")
    t4.add_column("Slice", width=5)
    t4.add_column("Thread", width=6)
    t4.add_column(axis[: width] + " ms", no_wrap=True)
    t4.add_column("Done", justify="right", width=4)
    for label, run in slices.items():
        for k, th in enumerate(run.threads):
            t4.add_row(label if k == 0 else "", th.name, Text(th.trace), ms(th.done_tick),
                       end_section=k == len(run.threads) - 1)
    console.print(t4)
    t5 = Table(title="Part 2: what the slice cost")
    for name, width_ in (("Slice", 5), ("Switches", 8), ("Switching ms", 9), ("Share of core time", 8),
                         ("L ready, no core ms", 7), ("L done at", 5), ("All done", 5)):
        t5.add_column(name, justify="left" if name == "Slice" else "right", width=width_)
    for label, run in slices.items():
        share = Fraction(run.switch_ticks, run.end_tick)
        t5.add_row(label, str(run.switches), ms(run.switch_ticks), f"{float(share):.0%}",
                   ms(l_ready[label]), ms(l_done[label]), ms(run.end_tick))
    console.print(t5)

    # ---- Part 3 ----
    gil_runs = {}
    for job_name, steps in (("Lookups", LOOKUP), ("Plans", PACKING_PLAN)):
        for build, gil in (("No GIL", False), ("GIL", True)):
            run = simulate(f"{job_name} {build}", CORES, steps, CORES, store_slots=None, gil=gil)
            check_pool_run(run, steps, None)
            gil_runs[(job_name, build)] = run
    assert gil_runs[("Lookups", "No GIL")].batch_ms == HOLD_MS
    assert gil_runs[("Plans", "No GIL")].batch_ms == PLAN_MS
    assert gil_runs[("Plans", "GIL")].batch_ms == CORES * PLAN_MS, "the GIL serializes CPU work"
    assert HOLD_MS < gil_runs[("Lookups", "GIL")].batch_ms < CORES * HOLD_MS, "waits still overlap"
    assert all(run.most_running == 1 for (_, build), run in gil_runs.items() if build == "GIL")
    assert [gil_runs[("Lookups", "GIL")].done_at[j] for j in range(CORES)] == [5, 6, 7, 8]
    assert [gil_runs[("Plans", "GIL")].done_at[j] for j in range(CORES)] == [5, 10, 15, 20]
    t6 = Table(title=f"Part 3: {CORES} jobs on {CORES} threads and {CORES} cores")
    for name, width_ in (("Jobs", 8), ("Build", 6), ("Most running", 7), ("Each job done at (ms)", 14),
                         ("Batch ms", 5)):
        t6.add_column(name, justify="left" if name in ("Jobs", "Build") else "right", width=width_)
    for (job_name, build), run in gil_runs.items():
        t6.add_row(job_name, build, str(run.most_running),
                   ", ".join(str(run.done_at[j]) for j in range(CORES)), str(run.batch_ms),
                   end_section=build == "GIL")
    console.print(t6)
    console.print(
        "\n[bold]Deterministic model.[/bold] Costs are invented inputs from the standard order "
        "workload; the 0.5 ms switch cost is a model input. Starting a thread, taking a job, and "
        "the GIL's own hand-over cost nothing here. Not measured: real elapsed time, real "
        "context-switch cost, thread memory, or a real store.\n"
    )

    # ---- Part 4 ----
    threads_before = threading.active_count()
    pool_obs, pool_done = real_pool_run()
    assert threading.active_count() == threads_before, "shutdown joined every pool thread"
    per_job_obs, per_job_done = real_per_job_run()
    assert threading.active_count() == threads_before, "every per-job thread was joined"
    demo = real_shutdown_demo()
    assert threading.active_count() == threads_before, "the demo pool's thread was joined"
    assert pool_done == per_job_done == REAL_JOBS
    for obs, bound in ((pool_obs, REAL_POOL), (per_job_obs, REAL_JOBS)):
        assert obs.broken == 0, "every wave of jobs was active together"
        assert obs.most_active == bound and len(obs.names) == bound
        assert sorted(obs.finished) == list(range(REAL_JOBS)) and obs.active == 0
    assert demo["ran"] == [0] and demo["result0"] == 0
    assert demo["cancelled"] == [False, True, True, True]
    assert demo["refused"] == "cannot schedule new futures after shutdown"

    gil_enabled = sys._is_gil_enabled()
    build = "free-threaded" if sysconfig.get_config_var("Py_GIL_DISABLED") else "standard (GIL)"
    console.print(
        f"[bold]Local observation ({platform.system()}, CPython {sys.version.split()[0]}, {build} build)."
        f"[/bold] GIL enabled now: sys._is_gil_enabled() = {gil_enabled}; os.cpu_count() = {os.cpu_count()}; "
        f"sys.getswitchinterval() = {sys.getswitchinterval()} s. Each job blocks in "
        f"time.sleep({REAL_SLEEP_S}); a barrier holds each wave of jobs until all of it is active, so the "
        "counts below never depend on timing."
    )
    t7 = Table(title=f"Part 4: {REAL_JOBS} real jobs, two ways")
    for name, width_ in (("Approach", 22), ("Threads used", 7), ("Most active", 6), ("Finished", 8),
                         ("In shared list", 6)):
        t7.add_column(name, justify="left" if name == "Approach" else "right", width=width_)
    for label, obs, done in ((f"Pool, max_workers={REAL_POOL}", pool_obs, pool_done),
                             (f"{REAL_JOBS} threading.Threads", per_job_obs, per_job_done)):
        t7.add_row(label, str(len(obs.names)), str(obs.most_active), str(done), str(len(obs.finished)))
    console.print(t7)
    cancelled = sum(demo["cancelled"])
    console.print(
        f"shutdown(wait=False, cancel_futures=True) on a 1-worker pool while job 0 ran: jobs run = "
        f"{demo['ran']}, {cancelled} queued jobs cancelled. submit() afterwards raised RuntimeError: "
        f"\"{demo['refused']}\". Threads alive after every join: {threading.active_count()} "
        f"(as before). Not measured: elapsed time or thread memory."
    )

    console.print("\n[bold yellow]Key Architect Insight[/bold yellow]")
    console.print(
        f"{JOBS} lookups: 1 thread {one.batch_ms} ms, 4 threads {four.batch_ms} ms, {SIZED} threads "
        f"{sized.batch_ms} ms, {per_job.threads_created} threads {per_job.batch_ms} ms. With "
        f"{BIG_JOBS:,} lookups, {SIZED} threads took {b_sized.batch_ms:,} ms and {BIG_JOBS:,} threads "
        f"{b_per_job.batch_ms:,} ms, with up to {b_per_job.store_line_most:,} of them blocked in the "
        f"store's line: past rate x hold time, more threads only move the queue downstream."
    )
    console.print(
        f"Slices: 1 ms gave {s1.switches} switches and L done at {ms(l_done['1 ms'])} ms; no "
        f"preemption gave {s_none.switches} switches and L at {ms(l_done['None'])} ms."
    )
    console.print(
        f"GIL: {CORES} threads computed {CORES} plans in {gil_runs[('Plans', 'GIL')].batch_ms} ms, "
        f"as one thread would; their waits still overlapped. Size thread pools for waits, not CPU work."
    )


if __name__ == "__main__":
    main()
