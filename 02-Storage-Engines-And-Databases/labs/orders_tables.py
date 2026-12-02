import sqlite3
from contextlib import closing

from rich.console import Console
from rich.table import Table

ITEM_LOOKUP = "SELECT id, item, quantity FROM orders WHERE item = ? ORDER BY id"


def create_orders_table(database: sqlite3.Connection) -> None:
    database.execute(
        """
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY,
            item TEXT NOT NULL CHECK (length(trim(item)) BETWEEN 1 AND 80),
            quantity INTEGER NOT NULL CHECK (quantity > 0)
        ) STRICT
        """
    )


def create_item_index(database: sqlite3.Connection) -> None:
    database.execute("CREATE INDEX IF NOT EXISTS orders_by_item ON orders (item)")


def lookup_item(database: sqlite3.Connection, item: str) -> tuple[str, list[tuple[int, str, int]]]:
    plan = "; ".join(row[3] for row in database.execute(f"EXPLAIN QUERY PLAN {ITEM_LOOKUP}", (item,)))
    orders = database.execute(ITEM_LOOKUP, (item,)).fetchall()
    return plan, orders


def main() -> None:
    with closing(sqlite3.connect(":memory:", autocommit=True)) as database:
        create_orders_table(database)
        database.executemany(
            "INSERT INTO orders (item, quantity) VALUES (?, ?)",
            (("notebook" if order_id % 64 == 0 else f"item-{order_id}", 1) for order_id in range(1, 257)),
        )
        scan, before = lookup_item(database, "notebook")
        create_item_index(database)
        search, after = lookup_item(database, "notebook")
        if before != after or [order[0] for order in after] != [64, 128, 192, 256]:
            raise RuntimeError("Both plans must return the same four orders")
        if "SCAN orders" not in scan or "orders_by_item" not in search:
            raise RuntimeError(f"Expected a scan and an indexed search, got {scan!r} and {search!r}")

        try:
            database.execute("INSERT INTO orders (item, quantity) VALUES (?, ?)", ("notebook", 0))
        except sqlite3.IntegrityError:
            constraint_result = "The quantity constraint rejected zero."
        else:
            raise RuntimeError("A zero-quantity order was accepted")

    table = Table(title="Same item lookup, the same 256 rows")
    table.add_column("Setup")
    table.add_column("SQLite query plan")
    table.add_column("Matches", justify="right")
    table.add_row("Without item index", scan, str(len(before)))
    table.add_row("With item index", search, str(len(after)))

    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] The index changed how SQLite found the rows, "
        f"not which rows it returned. A constraint protects a different thing: {constraint_result}"
    )


if __name__ == "__main__":
    main()