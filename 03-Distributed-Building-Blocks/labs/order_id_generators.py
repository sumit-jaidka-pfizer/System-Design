import sqlite3
from contextlib import closing
from uuid import uuid4, uuid7

from rich.console import Console
from rich.table import Table


class TimeWorkerCounter:
    def __init__(self, worker: int) -> None:
        if not 0 <= worker < 4:
            raise ValueError("The worker number must be from 0 to 3")
        self.worker = worker
        self.last_ms = -1
        self.counter = 0

    def issue(self, now_ms: int) -> int:
        if now_ms < self.last_ms:
            raise ValueError("Clock moved backward")
        if now_ms == self.last_ms:
            if self.counter == 3:
                raise ValueError("No counter slots left in this millisecond")
            self.counter += 1
        else:
            self.counter = 0
        self.last_ms = now_ms
        return 16 * now_ms + 4 * self.worker + self.counter


def sqlite_ids(count: int) -> list[int]:
    with closing(sqlite3.connect(":memory:", autocommit=True)) as database:
        database.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY)")
        return [
            database.execute("INSERT INTO orders DEFAULT VALUES RETURNING id").fetchone()[0]
            for _ in range(count)
        ]


def main() -> None:
    sample_size = 16
    first_worker = TimeWorkerCounter(1)
    toy_ids = [first_worker.issue(now_ms) for now_ms in (100, 100, 101)]
    try:
        first_worker.issue(100)
    except ValueError as error:
        clock_result = str(error)
    else:
        raise RuntimeError("The teaching generator accepted a backward clock")

    duplicate = TimeWorkerCounter(1).issue(100)
    separate_worker = TimeWorkerCounter(2).issue(100)
    if (toy_ids, duplicate, separate_worker) != ([1604, 1605, 1620], 1604, 1608):
        raise RuntimeError("Worker and clock test cases did not match")

    table = Table(title="ID order in small samples from one process")
    table.add_column("Generator")
    table.add_column("Distinct / issued", justify="right")
    table.add_column("Already sorted?")
    for label, ids in (
        ("UUIDv4", [uuid4().int for _ in range(sample_size)]),
        ("UUIDv7", [uuid7().int for _ in range(sample_size)]),
        ("SQLite-assigned IDs", sqlite_ids(sample_size)),
        ("Time, worker, counter", toy_ids),
    ):
        table.add_row(label, f"{len(set(ids))}/{len(ids)}", "Yes" if ids == sorted(ids) else "No")

    console = Console()
    console.print(table)
    console.print(f"Clock setback refused: {clock_result}.")
    console.print(f"Same worker number at the same time: {toy_ids[0]} and {duplicate} (collision).")
    console.print(f"Different worker number at the same time: {toy_ids[0]} and {separate_worker}.")
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] Order and uniqueness are separate properties. "
        "The clock and worker tests use a small model; no insert-cost timings were taken."
    )


if __name__ == "__main__":
    main()