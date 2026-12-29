from collections import deque
from dataclasses import dataclass, field

from rich.console import Console
from rich.table import Table
from rich.text import Text

JOBS = 5
SEND_MS = 1
STORE_REPLY_MS = 3
CHECK_REPLY_MS = 1
PLAN_MS = 5
MAX_MS = 200

# A job is a list of ("run", ms) and ("wait", ms) stages. Only "run" needs a worker's core.
type Stages = list[tuple[str, int]]

LOOKUP: Stages = [("run", SEND_MS), ("wait", STORE_REPLY_MS), ("run", CHECK_REPLY_MS)]
PACKING_PLAN: Stages = [("run", PLAN_MS)]

NOT_ACTIVE, WAITING, READY = " ", ".", "-"


@dataclass
class Job:
    stages: Stages
    stage: int = 0
    done_in_stage_ms: int = 0
    reply_due_ms: int = 0
    trace: str = ""

    @property
    def kind(self) -> str:
        return self.stages[self.stage][0] if self.stage < len(self.stages) else "done"

    @property
    def started(self) -> bool:
        return self.stage > 0 or self.done_in_stage_ms > 0

    def finish_stage(self, now_ms: int) -> None:
        self.stage, self.done_in_stage_ms = self.stage + 1, 0
        if self.kind == "wait":
            self.reply_due_ms = now_ms + self.stages[self.stage][1]

    def run_one_ms(self, now_ms: int) -> None:
        self.done_in_stage_ms += 1
        if self.done_in_stage_ms == self.stages[self.stage][1]:
            self.finish_stage(now_ms + 1)


@dataclass
class Run:
    jobs: list[Job]
    workers: int
    stuck_ms: int = 0
    done_at_ms: list[int] = field(default_factory=list)

    def column(self, ms: int) -> str:
        return "".join(job.trace[ms] for job in self.jobs)

    @property
    def all_done_ms(self) -> int:
        return max(self.done_at_ms)

    @property
    def instruction_ms(self) -> int:
        return sum(mark.isdigit() for job in self.jobs for mark in job.trace)

    @property
    def peak_in_progress(self) -> int:
        return max(sum(mark != NOT_ACTIVE for mark in self.column(ms)) for ms in range(self.all_done_ms))

    @property
    def peak_running(self) -> int:
        return max(sum(mark.isdigit() for mark in self.column(ms)) for ms in range(self.all_done_ms))


def simulate(job_stages: list[Stages], workers: int, switching: bool) -> Run:
    """Advance a virtual clock 1 ms at a time.

    switching=False: a worker keeps a job until it is done, even while the job waits.
    switching=True: a worker puts its job down after every 1 ms step and takes the job that has been ready longest.
    """
    run = Run([Job(stages) for stages in job_stages], workers)
    ready = deque(run.jobs)
    held: list[Job | None] = [None] * workers
    now_ms = 0
    while any(job.kind != "done" for job in run.jobs):
        assert now_ms < MAX_MS, "the model did not finish"
        for job in run.jobs:
            if job.kind == "wait" and job.reply_due_ms == now_ms:
                job.finish_stage(now_ms)
                if switching:
                    ready.append(job)
        for w, job in enumerate(held):
            if job is None:
                continue
            if job.kind == "done":
                held[w] = None
            elif switching:
                held[w] = None
                if job.kind == "run":
                    ready.append(job)
        for w in range(workers):
            if held[w] is None and ready:
                held[w] = ready.popleft()

        marks = {id(job): WAITING if job.kind == "wait" else READY if job.kind == "run" and job.started else NOT_ACTIVE
                 for job in run.jobs}
        for w, job in enumerate(held):
            if job is None:
                continue
            if job.kind == "run":
                marks[id(job)] = str(w + 1)
                job.run_one_ms(now_ms)
            else:
                run.stuck_ms += 1
        for job in run.jobs:
            job.trace += marks[id(job)]
        now_ms += 1
    run.done_at_ms = [len(job.trace.rstrip()) for job in run.jobs]
    return run


def check_run(run: Run, stages: Stages) -> None:
    run_ms = sum(ms for kind, ms in stages if kind == "run")
    wait_ms = sum(ms for kind, ms in stages if kind == "wait")
    for job in run.jobs:
        assert sum(mark.isdigit() for mark in job.trace) == run_ms
        assert job.trace.count(WAITING) == wait_ms
    for ms in range(run.all_done_ms):
        workers_used = [mark for mark in run.column(ms) if mark.isdigit()]
        assert len(workers_used) == len(set(workers_used)) <= run.workers
    assert run.instruction_ms == JOBS * run_ms
    assert run.all_done_ms * run.workers >= run.instruction_ms


def timeline_table(title: str, runs: dict[str, Run]) -> Table:
    longest_ms = max(run.all_done_ms for run in runs.values())
    table = Table(title=title)
    table.add_column("Run", width=14)
    table.add_column("Job", justify="right")
    table.add_column("".join(f"{ms:<5}" for ms in range(0, longest_ms, 5)) + " ms", no_wrap=True)
    table.add_column("Done at", justify="right")
    for label, run in runs.items():
        for number, job in enumerate(run.jobs, 1):
            table.add_row(
                label if number == 1 else "", str(number), Text(job.trace), str(run.done_at_ms[number - 1]),
                end_section=number == len(run.jobs),
            )
    return table


def main() -> None:
    console = Console()
    lookup_alone_ms = sum(ms for _, ms in LOOKUP)
    plan_alone_ms = sum(ms for _, ms in PACKING_PLAN)
    assert lookup_alone_ms == plan_alone_ms

    console.print("[bold]Five jobs, three ways to run them, on a virtual clock[/bold]")
    console.print(
        f"Order lookup: send request {SEND_MS} ms, wait for the store {STORE_REPLY_MS} ms, "
        f"check reply {CHECK_REPLY_MS} ms. Packing plan: compute for {PLAN_MS} ms, no wait. "
        f"Either job alone takes {lookup_alone_ms} ms."
    )
    console.print(
        "[bold]Predict first:[/bold] for five lookups, then for five packing plans, when is the last job done "
        "with one worker taking one job at a time, one worker switching between jobs, and two workers "
        "each taking one job at a time?\n"
    )

    ways = {"One at a time": (1, False), "Switching": (1, True), "Two workers": (2, False)}
    lookups = {label: simulate([LOOKUP] * JOBS, *way) for label, way in ways.items()}
    plans = {label: simulate([PACKING_PLAN] * JOBS, *way) for label, way in ways.items()}

    for runs, stages in ((lookups, LOOKUP), (plans, PACKING_PLAN)):
        for run in runs.values():
            check_run(run, stages)
        serial, switching, two = runs.values()
        assert (serial.peak_in_progress, serial.peak_running) == (1, 1)
        assert (switching.peak_in_progress, switching.peak_running) == (JOBS, 1)
        assert (two.peak_in_progress, two.peak_running) == (2, 2)
        assert serial.all_done_ms == JOBS * lookup_alone_ms
        assert two.all_done_ms == -(-JOBS // 2) * lookup_alone_ms
        # On one worker, the batch can never finish before all of its instructions have run.
        assert switching.all_done_ms == switching.instruction_ms
        assert min(serial.done_at_ms) == min(two.done_at_ms) == lookup_alone_ms < min(switching.done_at_ms)
    assert lookups["Switching"].all_done_ms < lookups["Two workers"].all_done_ms
    assert plans["Switching"].all_done_ms == plans["One at a time"].all_done_ms > plans["Two workers"].all_done_ms

    console.print("Key: 1 or 2 = running on that worker, . = waiting for the store,")
    console.print("- = started and ready, but no worker is free, blank = done or not started yet.")
    console.print("Read down one column: two digits means two jobs are running in that same ms.\n")
    console.print(timeline_table("Five order lookups", lookups))
    console.print(timeline_table("Five packing plans", plans))

    summary = Table(title="What each run did (virtual ms)")
    for column, width in (
        ("Jobs", 7), ("Run", 13), ("Most in progress", 8), ("Most running", 7),
        ("Total run", 5), ("Stuck", 5), ("First done", 5), ("All done", 4),
    ):
        summary.add_column(column, justify="left" if column in ("Jobs", "Run") else "right", width=width)
    for name, runs in (("Lookups", lookups), ("Plans", plans)):
        for label, run in runs.items():
            summary.add_row(
                name, label, str(run.peak_in_progress), str(run.peak_running), str(run.instruction_ms),
                str(run.stuck_ms), str(min(run.done_at_ms)), str(run.all_done_ms), end_section=label == "Two workers",
            )
    console.print(summary)
    console.print(
        "Total run = ms of instructions. Stuck = ms a worker held a waiting job and could do nothing else."
    )
    console.print(
        "\n[bold]Deterministic model.[/bold] Costs are invented inputs. Each worker has its own core, and "
        "switching costs nothing. Not measured: real elapsed time, real threads or cores, or a real store."
    )

    console.print("\n[bold yellow]Key Architect Insight[/bold yellow]")
    console.print(
        f"Switching kept {lookups['Switching'].peak_in_progress} jobs in progress but never ran more than "
        f"{lookups['Switching'].peak_running} at once. That filled the lookups' waits "
        f"({lookups['One at a time'].all_done_ms} ms down to {lookups['Switching'].all_done_ms} ms) and did nothing "
        f"for the plans' computing (still {plans['Switching'].all_done_ms} ms). Count jobs in progress and jobs "
        "running separately: only the second one is parallelism."
    )


if __name__ == "__main__":
    main()
