from dataclasses import dataclass, field

from rich.console import Console
from rich.table import Table

ORDERS_STORE = {42: "2 items, packed"}
CHECK_MS = 1
AUDIT_MS = 1
STORE_REPLY_MS = 30
FORMAT_MS = 1

type Outcome = tuple[str, str]


@dataclass
class Run:
    audit_log: list[str]
    clock_ms: int = 0
    trace: list[tuple[int, str, str, str]] = field(default_factory=list)

    def step(self, cost_ms: int) -> None:
        self.clock_ms += cost_ms

    def mark(self, point: str, what: str, caller: str) -> None:
        self.trace.append((self.clock_ms, point, what, caller))

    def time_of(self, *points: str) -> int:
        return next(at_ms for at_ms, point, _, _ in self.trace if point in points)

    def caller_stuck_ms(self, caller_moved_on_ms: int) -> int:
        # Stuck = the part of the wait the caller spends inside the call, with nothing running for it.
        return max(0, min(caller_moved_on_ms, self.time_of("resume")) - self.time_of("wait"))


def check_reply(order_id: int, row: str | None) -> Outcome:
    if row is None:
        return ("error", f"no order {order_id}")
    return ("result", row)


def eager_lookup(order_id: int, run: Run) -> Outcome:
    run.mark("start", f"lookup({order_id}) called", "in the call")
    run.step(CHECK_MS)
    run.step(AUDIT_MS)
    run.audit_log.append(f"order {order_id} looked up")
    run.mark("side effect", "audit entry added", "in the call")
    run.mark("wait", "request sent", "stuck waiting")
    run.step(STORE_REPLY_MS)
    row = ORDERS_STORE.get(order_id)
    run.mark("resume", "reply arrives", "in the call")
    run.step(FORMAT_MS)
    outcome = check_reply(order_id, row)
    run.mark(*outcome, f"gets {outcome[0]}")
    return outcome


@dataclass
class LookupState:
    order_id: int
    next_step: str = "start"
    outcome: Outcome | None = None
    saved: list[tuple[int, str, Outcome | None]] = field(default_factory=list)

    def save(self, at_ms: int, next_step: str, outcome: Outcome | None = None) -> None:
        self.next_step, self.outcome = next_step, outcome
        self.saved.append((at_ms, next_step, outcome))


type Reply = tuple[int, LookupState, str | None]


def start_lookup(lookup: LookupState, run: Run, replies: list[Reply]) -> str:
    assert lookup.next_step == "start"
    run.mark("start", f"lookup({lookup.order_id}) called", "in the call")
    run.step(CHECK_MS)
    run.step(AUDIT_MS)
    run.audit_log.append(f"order {lookup.order_id} looked up")
    run.mark("side effect", "audit entry added", "in the call")
    replies.append((run.clock_ms + STORE_REPLY_MS, lookup, ORDERS_STORE.get(lookup.order_id)))
    lookup.save(run.clock_ms, "check reply")
    run.mark("wait", "request sent", 'gets "pending"')
    return "pending"


def resume_lookup(lookup: LookupState, run: Run, row: str | None) -> None:
    assert lookup.next_step == "check reply"
    run.mark("resume", "reply arrives", "moved on")
    run.step(FORMAT_MS)
    lookup.save(run.clock_ms, "done", check_reply(lookup.order_id, row))
    assert lookup.outcome is not None
    run.mark(*lookup.outcome, "moved on")


def run_eager(order_id: int, audit_log: list[str]) -> tuple[Run, Outcome, int]:
    run = Run(audit_log)
    outcome = eager_lookup(order_id, run)
    return run, outcome, run.clock_ms


def run_call_wait_resume(order_id: int, audit_log: list[str]) -> tuple[Run, LookupState, int]:
    run = Run(audit_log)
    replies: list[Reply] = []
    lookup = LookupState(order_id)
    handed_back = start_lookup(lookup, run, replies)
    caller_moved_on_ms = run.clock_ms
    assert handed_back == "pending" and lookup.outcome is None
    while replies:
        due_ms, waiting, row = replies.pop(0)
        # The virtual clock jumps to the reply; if other work were still running, the resume would start later.
        run.clock_ms = max(run.clock_ms, due_ms)
        resume_lookup(waiting, run, row)
    assert lookup.outcome is not None
    return run, lookup, caller_moved_on_ms


def main() -> None:
    console = Console()
    console.print("[bold]One order lookup, two ways, on a virtual clock[/bold]")
    console.print(
        f"Step costs: check the number {CHECK_MS} ms, append audit entry {AUDIT_MS} ms, "
        f"store replies {STORE_REPLY_MS} ms after the request, check the reply {FORMAT_MS} ms."
    )
    console.print(
        "[bold]Predict first:[/bold] when may the caller move on, and when does the lookup complete, "
        "in each version? Does order 99's error leave an audit entry?\n"
    )

    eager_log: list[str] = []
    resumable_log: list[str] = []
    summary = Table(title="Both orders, both versions (virtual ms)")
    for column, width in (
        ("Version", 16), ("Order", 5), ("Ends with", 6), ("Side effect at", 7),
        ("Caller moves on at", 7), ("Complete at", 8), ("Caller stuck", 7),
    ):
        summary.add_column(column, justify="left" if column in ("Version", "Ends with") else "right", width=width)
    states = Table(title="Call/wait/resume: the lookup's saved state")
    for column in ("Order", "t (ms)", "next_step", "outcome"):
        states.add_column(column, justify="right" if column in ("Order", "t (ms)") else "left")

    traces: dict[int, tuple[Run, Run]] = {}
    for order_id in (42, 99):
        eager, outcome, eager_moved_ms = run_eager(order_id, eager_log)
        resumable, lookup, resumable_moved_ms = run_call_wait_resume(order_id, resumable_log)
        traces[order_id] = (eager, resumable)

        assert [point[:3] for point in eager.trace] == [point[:3] for point in resumable.trace]
        assert lookup.outcome == outcome
        assert [point for _, point, _, _ in eager.trace] == ["start", "side effect", "wait", "resume", outcome[0]]
        wait_ms, complete_ms = eager.time_of("wait"), eager.time_of("result", "error")
        assert complete_ms == CHECK_MS + AUDIT_MS + STORE_REPLY_MS + FORMAT_MS
        assert eager.time_of("side effect") < complete_ms
        assert lookup.saved == [(wait_ms, "check reply", None), (complete_ms, "done", outcome)]

        eager_stuck_ms = eager.caller_stuck_ms(eager_moved_ms)
        resumable_stuck_ms = resumable.caller_stuck_ms(resumable_moved_ms)
        assert eager_moved_ms == complete_ms and eager_stuck_ms == STORE_REPLY_MS
        assert resumable_moved_ms == wait_ms < complete_ms and resumable_stuck_ms == 0
        assert resumable.time_of("resume") == wait_ms + STORE_REPLY_MS

        for label, run, moved_ms, stuck_ms in (
            ("Eager", eager, eager_moved_ms, eager_stuck_ms),
            ("Call/wait/resume", resumable, resumable_moved_ms, resumable_stuck_ms),
        ):
            summary.add_row(
                label, str(order_id), outcome[0], str(run.time_of("side effect")),
                str(moved_ms), str(run.time_of("result", "error")), str(stuck_ms),
            )
        for at_ms, next_step, saved_outcome in lookup.saved:
            shown = "none yet" if saved_outcome is None else f"{saved_outcome[0]}: {saved_outcome[1]}"
            states.add_row(str(order_id), str(at_ms), next_step, shown)

    assert traces[42][0].trace[-1][1] == "result" and traces[99][0].trace[-1][1] == "error"
    assert eager_log == resumable_log == ["order 42 looked up", "order 99 looked up"]

    eager_42, resumable_42 = traces[42]
    trace = Table(title="Order 42: same points at the same times in both versions (asserted)")
    for column in ("t (ms)", "Point", "What happens", "Caller, eager", "Caller, call/wait/resume"):
        trace.add_column(column, justify="right" if column == "t (ms)" else "left")
    for (at_ms, point, what, eager_caller), (_, _, _, resumable_caller) in zip(eager_42.trace, resumable_42.trace):
        trace.add_row(str(at_ms), point, what, eager_caller, resumable_caller)

    console.print(trace)
    console.print(states)
    console.print(summary)
    console.print(f"Each version's audit log afterwards: {' | '.join(eager_log)}")
    console.print(
        "\n[bold]Deterministic model.[/bold] Step costs are invented inputs on a whole-number clock. "
        "Not measured: real elapsed time, a real network or orders store, or how a real computer schedules work. "
        "The caller has no work of its own; \"moved on\" means the call has returned."
    )

    eager_99 = traces[99][0]
    side_effect_lead_ms = eager_99.time_of("error") - eager_99.time_of("side effect")
    console.print("\n[bold yellow]Key Architect Insight[/bold yellow]")
    console.print(
        f"Splitting the lookup at its wait changed where the caller spends those {STORE_REPLY_MS} ms, "
        f"not when the lookup completes. Mark side effects on their own: order 99's audit entry was "
        f"visible {side_effect_lead_ms} ms before its error, and the error did not remove it."
    )


if __name__ == "__main__":
    main()
