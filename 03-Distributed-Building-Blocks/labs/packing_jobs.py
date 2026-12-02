import sqlite3
from collections import deque
from contextlib import closing
from dataclasses import dataclass

from rich.console import Console
from rich.table import Table


@dataclass(frozen=True)
class Job:
    job_id: str
    order_id: int


def offer(waiting: deque[Job], job: Job, capacity: int) -> bool:
    if len(waiting) >= capacity:
        return False
    waiting.append(job)
    return True


def deliver(database: sqlite3.Connection, job: Job, *, remember_job: bool) -> None:
    database.execute("BEGIN")
    try:
        apply_effect = not remember_job or database.execute(
            "INSERT INTO handled_jobs VALUES (?) ON CONFLICT(job_id) DO NOTHING", (job.job_id,)
        ).rowcount == 1
        if apply_effect:
            database.execute("INSERT INTO packing_actions VALUES (?)", (job.order_id,))
        database.execute("COMMIT")
    except sqlite3.Error:
        if database.in_transaction:
            database.execute("ROLLBACK")
        raise


def run_case(*, remember_job: bool) -> int:
    waiting: deque[Job] = deque()
    if not offer(waiting, Job("pack-42", 42), capacity=1):
        raise RuntimeError("The empty queue must have room for the first job")
    if offer(waiting, Job("pack-43", 43), capacity=1):
        raise RuntimeError("The queue accepted work beyond its waiting limit")

    with closing(sqlite3.connect(":memory:", autocommit=True)) as database:
        database.execute("CREATE TABLE handled_jobs (job_id TEXT PRIMARY KEY) STRICT")
        database.execute("CREATE TABLE packing_actions (order_id INTEGER NOT NULL) STRICT")
        job = waiting.popleft()
        deliver(database, job, remember_job=remember_job)
        waiting.append(job)
        deliver(database, waiting.popleft(), remember_job=remember_job)
        return database.execute("SELECT count(*) FROM packing_actions WHERE order_id = 42").fetchone()[0]


def main() -> None:
    table = Table(title="First delivery commits, but its acknowledgment is lost")
    table.add_column("Worker rule")
    table.add_column("Deliveries", justify="right")
    table.add_column("Packing rows for order 42", justify="right")

    for label, remember_job, expected in (("Act per delivery", False, 2), ("Remember job ID", True, 1)):
        effects = run_case(remember_job=remember_job)
        if effects != expected:
            raise RuntimeError(f"Expected {expected} packing rows for {label}, got {effects}")
        table.add_row(label, "2", str(effects))

    console = Console()
    console.print("Waiting capacity 1: the first job was admitted and the second was refused.")
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] A delivery can repeat even after a commit. "
        "Recording the job ID with the effect in one transaction makes this database effect happen once."
    )


if __name__ == "__main__":
    main()