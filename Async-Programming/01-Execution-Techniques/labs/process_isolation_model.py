"""Processes and isolation: shared state vs message transfer.

Runs the same order jobs (packing plans and lookups for orders 41, 42, 43)
three ways: as tasks on one event loop that share the orders records, on two
worker threads that share them, and in a pool of two worker processes that each
receive a pickled copy. An optional column uses Python 3.14's
InterpreterPoolExecutor (isolated interpreters inside one process).

Parts 1 and 2 are a deterministic model on a virtual clock: ownership, bytes
copied per job, crash blast radius, and batch time with an invented process
startup cost and copy rate. Parts 3 and 4 are local observations: real asyncio
tasks, a ThreadPoolExecutor, a ProcessPoolExecutor (at most 2 workers, spawn),
and an InterpreterPoolExecutor. They assert only properties that hold on every
run (what each caller saw, which exceptions arrived), never timings.

Run from the workspace root on Windows:
    .\\.venv\\Scripts\\python.exe -B .\\Async-Programming\\01-Execution-Techniques\\labs\\process_isolation_model.py

Spawn re-imports this file in every worker process (as "__mp_main__"), so the
module level only defines constants, classes, and top-level job functions;
everything that runs, including the Rich import, lives under the main guard.
"""

import asyncio
import math
import multiprocessing
import os
import pickle
import sys
import threading
from collections import deque
from concurrent.futures import InterpreterPoolExecutor, ProcessPoolExecutor, ThreadPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass, field

ORDER_IDS = (41, 42, 43)
ITEM_COUNT = {41: 1, 42: 2, 43: 3}
ITEMS_PER_BOX = 2

# Standard order workload, step A only (lookup), on the virtual clock in ms.
SEND_MS, STORE_WAIT_MS, CHECK_MS = 1, 3, 1
# Standard packing plan, plus an invented heavy plan (a full packing search).
PLAN_MS = 5
HEAVY_PLAN_MS = 200

WORKERS = 2
# Invented model inputs: starting one worker process, and how many pickled
# bytes the model copies per ms (pickle + pipe + unpickle together).
PROCESS_START_MS = 100
COPY_BYTES_PER_MS = 64_000
CATALOG_SKUS = 10_000
PICKLE_PROTOCOL = pickle.DEFAULT_PROTOCOL
MAX_MS = 5_000

# Module globals exist once per process (and once per interpreter). A worker
# that changes them changes only its own.
JOBS_RUN = 0
_JOBS_RUN_LOCK = threading.Lock()  # threads share JOBS_RUN; AP 2.5 explains why


# ---------------------------------------------------------------------------
# Top-level job functions: spawn workers find them by name after re-importing
# this module, so they cannot be lambdas or nested functions.
# ---------------------------------------------------------------------------
def order_record(order_id: int) -> dict:
    items = [{"sku": f"SKU-{order_id}{n:02d}", "qty": 1} for n in range(ITEM_COUNT[order_id])]
    return {"id": order_id, "items": items, "status": "packed" if order_id == 42 else "new"}


def pack_plan(record: dict) -> dict:
    """The packing-plan job: reads its record, writes the plan into it, returns a result."""
    global JOBS_RUN
    quantity = sum(item["qty"] for item in record["items"])
    boxes = math.ceil(quantity / ITEMS_PER_BOX)
    record["plan"] = f"{boxes} box(es)"  # a change to whatever record this worker holds
    with _JOBS_RUN_LOCK:
        JOBS_RUN += 1
    return {"order": record["id"], "boxes": boxes, "pid": os.getpid(), "module": __name__}


def fail_with_value_error(record: dict) -> dict:
    raise ValueError(f"order {record['id']}: bad item list")


def crash_worker(record: dict) -> dict:
    os._exit(1)  # a hard crash: the process ends at once, no exception, no cleanup


class RecordWithLock:
    """An order record that carries its own threading.Lock (an unsafe thing to copy)."""

    def __init__(self, record: dict) -> None:
        self.record = record
        self.lock = threading.Lock()


def pack_guarded(holder: RecordWithLock) -> dict:
    with holder.lock:
        return pack_plan(holder.record)


async def pack_as_task(record: dict) -> dict:
    await asyncio.sleep(0)  # give the other tasks a turn first
    return pack_plan(record)


async def run_as_tasks(records: dict[int, dict]) -> list[dict]:
    tasks = [asyncio.create_task(pack_as_task(records[order_id])) for order_id in ORDER_IDS]
    return [await task for task in tasks]


def build_catalog() -> dict:
    return {
        f"SKU-{n:05d}": {"name": f"Item {n}", "weight_g": 100 + n % 900, "box": "SML"[n % 3]}
        for n in range(CATALOG_SKUS)
    }


def pickled_size(obj: object) -> int:
    return len(pickle.dumps(obj, protocol=PICKLE_PROTOCOL))


def copy_ms(size: int) -> int:
    return size // COPY_BYTES_PER_MS  # whole ms, rounded down: small payloads cost 0 here


# ---------------------------------------------------------------------------
# Part 1-2: deterministic model
# ---------------------------------------------------------------------------
type Steps = list[tuple[str, int]]


@dataclass(frozen=True)
class Design:
    name: str
    workers: int
    overlap: bool  # a job gives its worker back while it waits (one event loop)
    shared_gil: bool  # every CPU ms needs the one interpreter lock of the process
    startup_ms: int  # when the first worker can take a job
    copies: bool  # inputs and results are pickled and copied between processes
    ship_catalog: bool = False


@dataclass
class SimJob:
    order_id: int
    steps: Steps
    step: int = 0
    left_ms: int = 0
    wait_until: int = -1
    done_at: int = -1
    cpu_ms: int = 0

    def __post_init__(self) -> None:
        self.left_ms = self.steps[0][1]

    @property
    def kind(self) -> str:
        return self.steps[self.step][0] if self.step < len(self.steps) else "done"

    def advance(self, now: int) -> None:
        self.step += 1
        if self.kind == "done":
            self.done_at = now
        elif self.kind == "wait":
            self.wait_until = now + self.steps[self.step][1]
        else:
            self.left_ms = self.steps[self.step][1]


@dataclass
class SimResult:
    jobs: list[SimJob]
    peak_cpu: int = 0

    @property
    def batch_ms(self) -> int:
        return max(job.done_at for job in self.jobs)


@dataclass(frozen=True)
class Workload:
    name: str
    steps: Steps
    in_bytes: dict[int, int] = field(default_factory=dict)  # pickled input per order
    out_bytes: dict[int, int] = field(default_factory=dict)  # pickled result per order


def job_steps(design: Design, workload: Workload, order_id: int, catalog_bytes: int) -> Steps:
    steps = list(workload.steps)
    if design.copies:
        extra = catalog_bytes if design.ship_catalog else 0
        steps = [("cpu", copy_ms(workload.in_bytes[order_id] + extra))] + steps
        steps.append(("cpu", copy_ms(workload.out_bytes[order_id])))
    return [step for step in steps if step[1] > 0]


def simulate(design: Design, workload: Workload, catalog_bytes: int) -> SimResult:
    jobs = [SimJob(order_id, job_steps(design, workload, order_id, catalog_bytes)) for order_id in ORDER_IDS]
    result = SimResult(jobs)
    ready = deque(jobs)
    held: list[SimJob | None] = [None] * design.workers
    gil_line: deque[SimJob] = deque()
    gil_owner: SimJob | None = None
    now = 0
    while any(job.done_at < 0 for job in jobs):
        assert now < MAX_MS, "the model did not finish"
        for job in jobs:
            if job.kind == "wait" and job.wait_until == now:
                job.advance(now)
                if design.overlap and job.kind != "done":
                    ready.append(job)
        for w, job in enumerate(held):
            if job is not None and (job.kind == "done" or (design.overlap and job.kind == "wait")):
                held[w] = None
        if now >= design.startup_ms:
            for w in range(design.workers):
                if held[w] is None and ready:
                    held[w] = ready.popleft()
        wants_cpu = [job for job in held if job is not None and job.kind == "cpu"]
        if design.shared_gil:
            # First come, first served; jobs that ask in the same ms join the
            # line in worker order, so ties go to the lower-numbered worker.
            gil_line.extend(job for job in wants_cpu if job not in gil_line and job is not gil_owner)
            if gil_owner is None and gil_line:
                gil_owner = gil_line.popleft()
            running = [gil_owner] if gil_owner in wants_cpu else []
        else:
            running = wants_cpu
        result.peak_cpu = max(result.peak_cpu, len(running))
        for job in running:
            job.cpu_ms += 1
            job.left_ms -= 1
            if job.left_ms == 0:
                if job is gil_owner:
                    gil_owner = None
                job.advance(now + 1)
        now += 1
    return result


def model_designs() -> list[Design]:
    return [
        Design("One event loop", 1, True, False, 0, False),
        Design("2 threads (GIL)", WORKERS, False, True, 0, False),
        Design("2 processes, new pool", WORKERS, False, False, PROCESS_START_MS, True),
        Design("2 processes, warm pool", WORKERS, False, False, 0, True),
        Design("2 procs, warm, +catalog", WORKERS, False, False, 0, True, ship_catalog=True),
    ]


def check_model(results: dict[str, dict[str, SimResult]], workloads: dict[str, Workload],
                catalog_copy: int) -> None:
    n = len(ORDER_IDS)
    waves = math.ceil(n / WORKERS)
    loop, threads, cold, warm, catalog = (results[d.name] for d in model_designs())
    for design_results in results.values():
        for name, sim in design_results.items():
            cpu_need = sum(ms for kind, ms in workloads[name].steps if kind == "cpu")
            for job in sim.jobs:
                assert job.cpu_ms >= cpu_need, "a job skipped some of its CPU work"
    # One interpreter lock: never more than one CPU ms at once in one process.
    for design_results in (loop, threads):
        assert all(sim.peak_cpu == 1 for sim in design_results.values())
    assert all(sim.peak_cpu == WORKERS for sim in warm.values())
    for plans, cpu in (("3 plans 5 ms", PLAN_MS), ("3 plans 200 ms", HEAVY_PLAN_MS)):
        assert loop[plans].batch_ms == threads[plans].batch_ms == n * cpu
        assert warm[plans].batch_ms == waves * cpu
        assert cold[plans].batch_ms == PROCESS_START_MS + waves * cpu
        assert catalog[plans].batch_ms == waves * (cpu + catalog_copy)
    assert catalog_copy > 0
    # Short CPU work: starting processes or shipping a catalog costs more than it saves.
    assert cold["3 plans 5 ms"].batch_ms > loop["3 plans 5 ms"].batch_ms
    assert catalog["3 plans 5 ms"].batch_ms > loop["3 plans 5 ms"].batch_ms
    # Long CPU work: processes win even after paying the startup cost.
    assert warm["3 plans 200 ms"].batch_ms < cold["3 plans 200 ms"].batch_ms < threads["3 plans 200 ms"].batch_ms
    # Waits: the loop overlaps them in one worker; processes add nothing but cost.
    assert loop["3 lookups"].batch_ms < min(threads["3 lookups"].batch_ms, warm["3 lookups"].batch_ms)
    assert cold["3 lookups"].batch_ms == PROCESS_START_MS + warm["3 lookups"].batch_ms
    # Loop: sends back to back, the waits overlap, then the checks.
    assert loop["3 lookups"].batch_ms == n * SEND_MS + STORE_WAIT_MS + CHECK_MS
    # Threads: at 5 ms, order 43's send (worker 0) and order 42's check (worker 1)
    # both want the GIL; the tie goes to the lower-numbered worker (trace in note).
    assert threads["3 lookups"].batch_ms == 10


# ---------------------------------------------------------------------------
# Part 3-4: local observation with real runtimes
# ---------------------------------------------------------------------------
@dataclass
class RealRun:
    design: str
    results: list[dict]
    records: dict[int, dict]
    jobs_run_in_caller: int

    @property
    def same_process(self) -> bool:
        return all(r["pid"] == os.getpid() for r in self.results)

    @property
    def caller_sees_plan(self) -> bool:
        seen = ["plan" in record for record in self.records.values()]
        assert len(set(seen)) == 1, "some changes visible and some not"
        return seen[0]


def fresh_records() -> dict[int, dict]:
    return {order_id: order_record(order_id) for order_id in ORDER_IDS}


def expected_boxes(order_id: int) -> int:
    return math.ceil(ITEM_COUNT[order_id] / ITEMS_PER_BOX)


def real_run(design: str, runner) -> RealRun:
    global JOBS_RUN
    JOBS_RUN = 0
    records = fresh_records()
    results = runner(records)
    assert [r["order"] for r in results] == list(ORDER_IDS)
    assert [r["boxes"] for r in results] == [expected_boxes(i) for i in ORDER_IDS], "wrong result"
    return RealRun(design, results, records, JOBS_RUN)


def submit_returns(pool, fn, arg):
    """submit() must return a future: the pool pickles later, on a helper thread."""
    try:
        return pool.submit(fn, arg)
    except Exception as error:
        raise AssertionError(f"submit() itself raised {type(error).__name__}") from error


def observe_failures(pool: ProcessPoolExecutor) -> list[tuple[str, str, str, str]]:
    rows = []
    record = order_record(42)

    future = submit_returns(pool, lambda r: r, record)
    try:
        future.result()  # the pickling error arrives here, not at submit()
        raise AssertionError("a lambda reached a worker process")
    except pickle.PicklingError:
        rows.append(("Processes", "job is a lambda", "PicklingError", "usable"))

    holder = RecordWithLock(record)
    future = submit_returns(pool, pack_guarded, holder)
    try:
        future.result()
        raise AssertionError("a lock was copied to a worker process")
    except TypeError as error:
        assert "cannot pickle '_thread.lock' object" in str(error)
        rows.append(("Processes", "record holds a Lock", "TypeError: cannot pickle", "usable"))
    assert "plan" not in record, "the caller's record changed"

    try:
        pool.submit(fail_with_value_error, record).result()
        raise AssertionError("the job did not fail")
    except ValueError:
        rows.append(("Processes", "job raises ValueError", "ValueError (that job)", "usable"))
    assert pool.submit(pack_plan, order_record(41)).result()["boxes"] == expected_boxes(41)

    with ThreadPoolExecutor(max_workers=WORKERS) as threads:
        shared = RecordWithLock(order_record(42))
        assert threads.submit(pack_guarded, shared).result()["boxes"] == expected_boxes(42)
        assert "plan" in shared.record, "a thread works on the caller's own object"
    rows.append(("Threads", "record holds a Lock", "result (no copy made)", "usable"))

    # A hard crash: one worker, so the queued jobs are still pending when it dies.
    crash_pool = ProcessPoolExecutor(max_workers=1)
    futures = [crash_pool.submit(crash_worker, record)]
    futures += [crash_pool.submit(pack_plan, order_record(i)) for i in (41, 43)]
    broken = 0
    for future in futures:
        try:
            future.result()
        except BrokenProcessPool:
            broken += 1
    assert broken == len(futures), "a pending job survived the broken pool"
    try:
        crash_pool.submit(pack_plan, order_record(41))
        raise AssertionError("a broken pool accepted new work")
    except BrokenProcessPool:
        pass
    crash_pool.shutdown()
    assert "plan" not in record and record == order_record(42), "the caller's record changed"
    rows.append(("Processes", "os._exit(1) + 2 queued", f"BrokenProcessPool x{broken}", "broken"))
    return rows


def observe_interpreters() -> tuple[RealRun, str]:
    from concurrent.interpreters import NotShareableError

    with InterpreterPoolExecutor(max_workers=WORKERS) as interpreters:
        run = real_run("Interpreters", lambda records: [
            interpreters.submit(pack_plan, records[i]).result() for i in ORDER_IDS
        ])
        try:
            interpreters.submit(pack_guarded, RecordWithLock(order_record(42))).result()
            raise AssertionError("a lock was shared with another interpreter")
        except NotShareableError:
            error_name = "NotShareableError"
        try:
            boxes = interpreters.submit(pack_plan, order_record(43)).result()["boxes"]
        except Exception as error:
            raise AssertionError("the interpreter pool stopped working") from error
        assert boxes == expected_boxes(43), "the interpreter pool returned a wrong plan"
    return run, error_name


def main() -> None:
    from rich.console import Console
    from rich.table import Table

    console = Console()
    assert PICKLE_PROTOCOL == 5
    catalog = build_catalog()
    record_42 = order_record(42)
    sizes = {
        "Order ID only": pickled_size(42),
        "Order record": pickled_size(record_42),
        "Record + catalog": pickled_size((record_42, catalog)),
        "Result (plan)": pickled_size({"order": 42, "boxes": 1}),
    }
    catalog_bytes = pickled_size(catalog)
    catalog_copy = copy_ms(sizes["Record + catalog"])
    assert sizes["Order ID only"] < sizes["Order record"] < 1_000 < sizes["Record + catalog"]

    console.print("[bold]Processes and isolation: shared state vs message transfer[/bold]")
    console.print(
        f"Jobs: orders {', '.join(map(str, ORDER_IDS))}. Lookup (standard step A): send {SEND_MS}, "
        f"wait {STORE_WAIT_MS}, check {CHECK_MS} ms. Packing plan: CPU {PLAN_MS} ms; heavy plan: "
        f"CPU {HEAVY_PLAN_MS} ms (invented)."
    )
    console.print(
        f"Model inputs (invented): starting a worker process {PROCESS_START_MS} ms; copying "
        f"{COPY_BYTES_PER_MS:,} pickled bytes per ms, rounded down; catalog of "
        f"{CATALOG_SKUS:,} SKUs. Pickle protocol {PICKLE_PROTOCOL}."
    )
    console.print(
        "[bold]Predict first:[/bold] which finishes three 5 ms plans first: one event loop, 2 threads, "
        "or 2 worker processes? Three 200 ms plans? And after a worker process writes a plan into "
        "order 42's record, does the caller's record show it?\n"
    )

    # Part 1: ownership (model) ------------------------------------------------
    owner = Table(title="Part 1: who owns order 42's record (model)")
    for column, width in (("Design", 13), ("Owner", 15), ("Who may change it", 15),
                          ("Copies per job", 6), ("One job hard-crashes", 15)):
        owner.add_column(column, width=width, justify="right" if column.startswith("Copies") else "left")
    copies_per_job = {d.name: 2 if d.copies else 0 for d in model_designs()}
    owner.add_row("Tasks on one loop", "the one process", "any task, between waits",
                  str(copies_per_job["One event loop"]), "process dies: all jobs")
    owner.add_row("2 threads", "the one process", "any thread, any instant",
                  str(copies_per_job["2 threads (GIL)"]), "process dies: all jobs")
    owner.add_row("2 processes", "caller; each worker its own copy", "each owner its own copy",
                  str(copies_per_job["2 processes, warm pool"]), "pool breaks; caller lives")
    owner.add_row("2 interpreters*", "each interpreter its own copy", "each owner its own copy",
                  "2", "process dies: all jobs")
    console.print(owner)
    console.print("Copies per job: the input pickled to the worker, the result pickled back.")
    console.print("* Optional: InterpreterPoolExecutor, isolated interpreters in one process.")

    # Part 2: data copy and batch time (model) -----------------------------------
    sizes_table = Table(title="Part 2a: what one job sends (model)")
    for column, width in (("Payload", 16), ("Bytes", 7), ("Copy ms", 5),
                          ("5 ms plan job", 6), ("200 ms plan job", 6)):
        sizes_table.add_column(column, width=width, justify="left" if column == "Payload" else "right")
    for payload, size in sizes.items():
        is_input = payload != "Result (plan)"
        sizes_table.add_row(
            payload, f"{size:,}", str(copy_ms(size)),
            str(PLAN_MS + copy_ms(size)) if is_input else "-",
            str(HEAVY_PLAN_MS + copy_ms(size)) if is_input else "-",
        )
    console.print(sizes_table)
    console.print("Plan job = copy in + CPU, on the worker (result copy 0 ms here).")

    workloads = {
        "3 lookups": Workload("3 lookups", [("cpu", SEND_MS), ("wait", STORE_WAIT_MS), ("cpu", CHECK_MS)],
                              {i: pickled_size(i) for i in ORDER_IDS},
                              {i: pickled_size(order_record(i)) for i in ORDER_IDS}),
        "3 plans 5 ms": Workload("3 plans 5 ms", [("cpu", PLAN_MS)],
                                 {i: pickled_size(order_record(i)) for i in ORDER_IDS},
                                 {i: pickled_size({"order": i, "boxes": expected_boxes(i)}) for i in ORDER_IDS}),
    }
    workloads["3 plans 200 ms"] = Workload("3 plans 200 ms", [("cpu", HEAVY_PLAN_MS)],
                                           workloads["3 plans 5 ms"].in_bytes, workloads["3 plans 5 ms"].out_bytes)
    results = {d.name: {name: simulate(d, w, catalog_bytes) for name, w in workloads.items()}
               for d in model_designs()}
    check_model(results, workloads, catalog_copy)

    batch = Table(title="Part 2b: batch done at (virtual ms, model)")
    batch.add_column("Design", width=23)
    for name in workloads:
        batch.add_column(name, justify="right", width=8)
    batch.add_column("Most CPU at once", justify="right", width=8)
    for design in model_designs():
        row = results[design.name]
        batch.add_row(design.name, *("-" if design.ship_catalog and name == "3 lookups" else str(row[name].batch_ms)
                                     for name in workloads),
                      str(max(sim.peak_cpu for sim in row.values())))
    console.print(batch)
    console.print(
        "Threads hold their job through its wait and share one interpreter lock (GIL). "
        "Each process has its own interpreter and lock. +catalog: every plan job ships the whole catalog."
    )

    # Part 3: real runtimes (local observation) -----------------------------------
    assert multiprocessing.get_start_method() == "spawn"
    runs = [real_run("Tasks, one loop", lambda records: asyncio.run(run_as_tasks(records)))]
    with ThreadPoolExecutor(max_workers=WORKERS) as threads:
        runs.append(real_run("2 threads", lambda records: list(threads.map(pack_plan, records.values()))))
    with ProcessPoolExecutor(max_workers=WORKERS) as processes:
        runs.append(real_run("2 processes", lambda records: list(processes.map(pack_plan, records.values()))))
        reuse_pids = {processes.submit(pack_plan, order_record(i)).result()["pid"] for i in ORDER_IDS * 2}
        failure_rows = observe_failures(processes)
    assert 1 <= len(reuse_pids) <= WORKERS and os.getpid() not in reuse_pids
    interpreter_run, interpreter_error = observe_interpreters()
    runs.append(interpreter_run)
    failure_rows.append(("Interpreters", "record holds a Lock", interpreter_error, "usable"))

    tasks_run, threads_run, process_run, _ = runs
    for run in (tasks_run, threads_run):
        assert run.same_process and run.caller_sees_plan and run.jobs_run_in_caller == len(ORDER_IDS)
        assert {r["module"] for r in run.results} == {"__main__"}
    assert not process_run.same_process and not process_run.caller_sees_plan
    assert process_run.jobs_run_in_caller == 0
    assert {r["module"] for r in process_run.results} == {"__mp_main__"}
    assert interpreter_run.same_process and not interpreter_run.caller_sees_plan
    assert interpreter_run.jobs_run_in_caller == 0
    assert all(r["module"] != "__main__" for r in interpreter_run.results)
    assert process_run.records == fresh_records(), "a worker process changed the caller's records"

    real = Table(title="Part 3: the same 3 plan jobs on real runtimes")
    for column, width in (("Design", 14), ("Same process as caller", 8), ("Caller's record has plan", 8),
                          ("Caller's JOBS_RUN", 8), ("Job ran in module", 16)):
        real.add_column(column, width=width, justify="left" if column in ("Design", "Job ran in module") else "right")
    for run in runs:
        real.add_row(run.design, "yes" if run.same_process else "no", "yes" if run.caller_sees_plan else "no",
                     str(run.jobs_run_in_caller), sorted({r["module"] for r in run.results})[0])
    console.print(real)
    console.print(
        f"Start method: {multiprocessing.get_start_method()}. Results were correct in every design "
        f"(asserted). {len(ORDER_IDS) * 2} more jobs reused at most {WORKERS} worker processes "
        "(asserted)."
    )

    failures = Table(title="Part 4: what crosses, and what breaks (real)")
    for column, width in (("Runner", 12), ("Case", 22), ("Caller saw", 25), ("Pool after", 6)):
        failures.add_column(column, width=width)
    for row in failure_rows:
        failures.add_row(*row)
    console.print(failures)
    console.print("The caller's process survived every row; its record 42 was unchanged (asserted).")

    console.print(
        f"\n[bold]Deterministic model[/bold] (Parts 1-2): costs are invented inputs; copies run "
        "on the worker; processes start together. [bold]Local observation[/bold] (Parts 3-4, Windows, "
        f"CPython {sys.version.split()[0]}, GIL enabled: {sys._is_gil_enabled()}): real tasks, threads, "
        f"{WORKERS} processes, {WORKERS} interpreters. Not measured: real startup or copy time, real "
        "CPU parallelism, or memory per process."
    )

    loop, cold, warm, with_catalog = (results[name] for name in
                                      ("One event loop", "2 processes, new pool", "2 processes, warm pool",
                                       "2 procs, warm, +catalog"))
    console.print("\n[bold yellow]Key Architect Insight[/bold yellow]")
    console.print(
        "A worker process gets a copy: it wrote a plan into its copy of order 42, and the caller's "
        "record never changed. Changes come back only as a pickled result."
    )
    console.print(
        f"Three 5 ms plans: {loop['3 plans 5 ms'].batch_ms} ms on one loop, "
        f"{cold['3 plans 5 ms'].batch_ms} ms in a new process pool. Three 200 ms plans: "
        f"{loop['3 plans 200 ms'].batch_ms} ms on one loop, {cold['3 plans 200 ms'].batch_ms} ms in a new "
        f"pool, {warm['3 plans 200 ms'].batch_ms} ms in a warm one. Processes pay off only when the CPU "
        "work is large next to startup and copying."
    )
    console.print(
        f"Shipping the catalog with each 5 ms plan turned {warm['3 plans 5 ms'].batch_ms} ms into "
        f"{with_catalog['3 plans 5 ms'].batch_ms} ms: send IDs and small inputs, not catalogs."
    )


if __name__ == "__main__":
    main()
