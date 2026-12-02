from rich.console import Console
from rich.table import Table


def trace_request(
    arrival_ms: int | None, return_delay_ms: int | None, deadline_ms: int
) -> tuple[int | None, int | None, bool, bool]:
    commit_ms = arrival_ms
    reply_ms = (
        commit_ms + return_delay_ms
        if commit_ms is not None and return_delay_ms is not None
        else None
    )
    committed_by_deadline = commit_ms is not None and commit_ms <= deadline_ms
    reply_in_time = reply_ms is not None and reply_ms <= deadline_ms
    return commit_ms, reply_ms, committed_by_deadline, reply_in_time


def main() -> None:
    deadline_ms = 50
    table = Table(title=f"One create request with a {deadline_ms} ms client deadline")
    table.add_column("Message trace")
    table.add_column("Client result")
    table.add_column("Commit time", justify="right")
    table.add_column("Committed by deadline?")
    for label, arrival, return_delay, expected in (
        ("Both directions timely", 5, 5, (5, 10, True, True)),
        ("Request lost", None, 5, (None, None, False, False)),
        ("Reply lost", 5, None, (5, None, True, False)),
        ("Slow return path", 5, 80, (5, 85, True, False)),
        ("Slow outward path", 80, 5, (80, 85, False, False)),
    ):
        observed = trace_request(arrival, return_delay, deadline_ms)
        if observed != expected:
            raise RuntimeError(f"Unexpected trace for {label}: {observed}")
        commit_ms, reply_ms, committed_by_deadline, reply_in_time = observed
        table.add_row(
            label,
            f"201 at {reply_ms} ms" if reply_in_time else "Timeout",
            f"{commit_ms} ms" if commit_ms is not None else "None",
            "Yes" if committed_by_deadline else "No",
        )

    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] A timeout says the client had no timely reply. "
        "It does not tell you whether the order is absent, already committed, or still on its way."
    )


if __name__ == "__main__":
    main()