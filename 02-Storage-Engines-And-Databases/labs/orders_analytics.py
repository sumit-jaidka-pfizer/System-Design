import sqlite3
from collections.abc import Callable
from contextlib import closing
from statistics import median
from time import perf_counter_ns

import duckdb
from rich.console import Console
from rich.table import Table

from orders_tables import create_orders_table

POINT_QUERY = "SELECT id, item, quantity FROM orders WHERE id = ?"
REPORT_QUERY = "SELECT item, sum(quantity) FROM orders GROUP BY item ORDER BY item"


def median_ms(fetch: Callable[[], object], repeats: int) -> float:
    fetch()
    samples = []
    for _ in range(repeats):
        started = perf_counter_ns()
        fetch()
        samples.append(perf_counter_ns() - started)
    return median(samples) / 1_000_000


def main() -> None:
    row_count = 50_000
    lookup_id = row_count - 17

    with (
        closing(sqlite3.connect(":memory:", autocommit=True)) as sqlite_database,
        closing(duckdb.connect(":memory:", config={"threads": "1"})) as duck_database,
    ):
        create_orders_table(sqlite_database)
        sqlite_database.executemany(
            "INSERT INTO orders (id, item, quantity) VALUES (?, ?, ?)",
            ((order_id, f"item-{(order_id - 1) % 128}", 1 + (order_id - 1) % 5) for order_id in range(1, row_count + 1)),
        )
        duck_database.execute("CREATE TABLE orders (id BIGINT PRIMARY KEY, item VARCHAR NOT NULL, quantity INTEGER NOT NULL)")
        duck_database.execute(
            """
            INSERT INTO orders
            SELECT order_id, 'item-' || CAST((order_id - 1) % 128 AS VARCHAR), 1 + (order_id - 1) % 5
            FROM range(1, ?) AS sequence(order_id)
            """,
            (row_count + 1,),
        )

        def sqlite_point() -> list[tuple[int, str, int]]:
            return sqlite_database.execute(POINT_QUERY, (lookup_id,)).fetchall()

        def duck_point() -> list[tuple[int, str, int]]:
            return duck_database.execute(POINT_QUERY, (lookup_id,)).fetchall()

        def sqlite_report() -> list[tuple[str, int]]:
            return sqlite_database.execute(REPORT_QUERY).fetchall()

        def duck_report() -> list[tuple[str, int]]:
            return duck_database.execute(REPORT_QUERY).fetchall()

        point = sqlite_point()
        report = sqlite_report()
        if len(point) != 1 or point != duck_point():
            raise RuntimeError("The two engines did not return the same order")
        if len(report) != 128 or sum(quantity for _, quantity in report) != 150_000 or report != duck_report():
            raise RuntimeError("The two engines did not return the same report")

        table = Table(title=f"SQLite and DuckDB: the same {row_count:,} orders in memory")
        table.add_column("Query")
        table.add_column("Returned rows", justify="right")
        table.add_column("SQLite median (ms)", justify="right")
        table.add_column("DuckDB median (ms)", justify="right")
        table.add_row("Order by primary key", str(len(point)), f"{median_ms(sqlite_point, 101):.3f}", f"{median_ms(duck_point, 101):.3f}")
        table.add_row("Total quantities by item", str(len(report)), f"{median_ms(sqlite_report, 7):.3f}", f"{median_ms(duck_report, 7):.3f}")

    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] The point lookup and report ask the engines "
        "to do different work. Both produced identical answers; the timings include fetching the results in Python."
    )


if __name__ == "__main__":
    main()