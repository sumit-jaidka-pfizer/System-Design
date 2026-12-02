import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from rich.console import Console
from rich.table import Table

from orders_tables import create_orders_table


def read_quantity(database: sqlite3.Connection) -> int:
    return database.execute("SELECT quantity FROM orders WHERE id = 1").fetchone()[0]


def main() -> None:
    with TemporaryDirectory(prefix="orders-wal-lab-") as temporary:
        path = Path(temporary) / "orders.db"
        with (
            closing(sqlite3.connect(path, autocommit=True)) as writer,
            closing(sqlite3.connect(path, autocommit=True, timeout=0)) as reader,
        ):
            mode = writer.execute("PRAGMA journal_mode = WAL").fetchone()[0]
            if mode != "wal":
                raise RuntimeError(f"Expected WAL mode, got {mode!r}")
            create_orders_table(writer)
            writer.execute("INSERT INTO orders (item, quantity) VALUES (?, ?)", ("notebook", 1))

            writer.execute("BEGIN IMMEDIATE")
            try:
                reader.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as error:
                if error.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                    raise
                competing_writer = error.sqlite_errorname
            else:
                raise RuntimeError("Both connections started write transactions")

            reader.execute("BEGIN")
            before = read_quantity(reader)
            writer.execute("UPDATE orders SET quantity = ? WHERE id = 1", (2,))
            before_commit = read_quantity(reader)
            writer.execute("COMMIT")
            same_snapshot = read_quantity(reader)
            reader.execute("COMMIT")
            next_snapshot = read_quantity(reader)

            writer.execute("BEGIN IMMEDIATE")
            writer.execute("UPDATE orders SET quantity = ? WHERE id = 1", (9,))
            try:
                writer.execute("INSERT INTO orders (item, quantity) VALUES (?, ?)", ("notebook", 0))
            except sqlite3.IntegrityError:
                writer_after_error = read_quantity(writer)
                writer.execute("ROLLBACK")
            else:
                raise RuntimeError("Expected the quantity constraint to fail")
            after_rollback = read_quantity(reader)
            order_count = reader.execute("SELECT count(*) FROM orders").fetchone()[0]

    observed = (before, before_commit, same_snapshot, next_snapshot, writer_after_error, after_rollback, order_count)
    if observed != (1, 1, 1, 2, 9, 2, 1):
        raise RuntimeError("The snapshot or rollback result did not match the transaction setup")

    table = Table(title="Two connections to one SQLite WAL database")
    table.add_column("What we tried")
    table.add_column("Observed")
    table.add_row("Start a second writer while the first holds the write lock", competing_writer)
    table.add_row("Reader before any update", f"Quantity {before}")
    table.add_row("Same reader before the writer commits", f"Quantity {before_commit}")
    table.add_row("Same reader after the writer commits", f"Quantity {same_snapshot}")
    table.add_row("Read after ending the old snapshot", f"Quantity {next_snapshot}")
    table.add_row("Writer after the rejected insert, before rollback", f"Quantity {writer_after_error}")
    table.add_row("Reader after rollback", f"Quantity {after_rollback}; {order_count} order")

    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] A reader can keep an earlier snapshot "
        "while one writer commits. Rolling back a batch also discarded the earlier valid update."
    )


if __name__ == "__main__":
    main()