import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from rich.console import Console
from rich.table import Table


class SimulatedStop(Exception):
    pass


@dataclass
class PaymentLedger:
    entries: dict[str, int] = field(default_factory=dict)

    def apply(self, action_key: str, amount: int) -> None:
        if self.entries.setdefault(action_key, amount) != amount:
            raise RuntimeError("An action key was reused with a different amount")


def create_tables(database: sqlite3.Connection) -> None:
    database.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, status TEXT NOT NULL) STRICT")
    database.execute("CREATE TABLE outbox (event_id TEXT PRIMARY KEY, order_id INTEGER NOT NULL) STRICT")


def save_checkout(database: sqlite3.Connection, *, atomic: bool, stop_here: bool) -> None:
    if atomic:
        database.execute("BEGIN")
    try:
        database.execute("INSERT INTO orders VALUES (42, 'pending')")
        if stop_here:
            raise SimulatedStop("Stopped after inserting the order, before inserting its message")
        database.execute("INSERT INTO outbox VALUES ('checkout-42', 42)")
        if atomic:
            database.execute("COMMIT")
    except Exception:
        if database.in_transaction:
            database.execute("ROLLBACK")
        raise


def order_status(database: sqlite3.Connection, order_id: int) -> str:
    saved = database.execute("SELECT status FROM orders WHERE id = ?", (order_id,)).fetchone()
    if saved is None:
        raise RuntimeError(f"Checkout cannot find order {order_id}")
    return saved[0]


def run_checkout(
    database: sqlite3.Connection, payments: PaymentLedger, event_id: str, order_id: int, *, stock_available: bool
) -> None:
    if order_status(database, order_id) != "pending":
        return

    payments.apply(f"{event_id}:charge", 20)
    if stock_available:
        status = "confirmed"
    else:
        payments.apply(f"{event_id}:refund", -20)
        status = "cancelled"
    database.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))


def main() -> None:
    rows = Table(title="Order and outbox rows after closing and reopening each file")
    rows.add_column("Crash point modeled")
    rows.add_column("Orders", justify="right")
    rows.add_column("Pending messages", justify="right")

    with TemporaryDirectory(prefix="orders-outbox-lab-") as temporary:
        for label, atomic, stop_here, expected in (
            ("Separate writes: stop after order", False, True, (1, 0)),
            ("Outbox: stop before local commit", True, True, (0, 0)),
            ("Outbox: stop after local commit, before send", True, False, (1, 1)),
        ):
            path = Path(temporary) / f"orders-{atomic}-{stop_here}.db"
            with closing(sqlite3.connect(path, autocommit=True)) as database:
                create_tables(database)
                try:
                    save_checkout(database, atomic=atomic, stop_here=stop_here)
                except SimulatedStop:
                    if not stop_here:
                        raise

            with closing(sqlite3.connect(path, autocommit=True)) as database:
                order_count = database.execute("SELECT count(*) FROM orders").fetchone()[0]
                messages = database.execute("SELECT event_id, order_id FROM outbox").fetchall()
            if (order_count, len(messages)) != expected:
                raise RuntimeError(f"Unexpected state after {label}")
            rows.add_row(label, str(order_count), str(len(messages)))

        if messages != [("checkout-42", 42)]:
            raise RuntimeError("Expected one saved checkout message")
        event_id, order_id = messages[0]
        payments = PaymentLedger()
        payments.apply(f"{event_id}:charge", 20)
        with closing(sqlite3.connect(path, autocommit=True)) as database:
            run_checkout(database, payments, event_id, order_id, stock_available=False)
            after_resume = order_status(database, order_id)
            recorded_on_resume = payments.entries.copy()
        with closing(sqlite3.connect(path, autocommit=True)) as database:
            run_checkout(database, payments, event_id, order_id, stock_available=True)
            after_replay = order_status(database, order_id)

    expected = {"checkout-42:charge": 20, "checkout-42:refund": -20}
    if (after_resume, recorded_on_resume) != ("cancelled", expected):
        raise RuntimeError("Resuming checkout did not preserve the charge and record one refund")
    if (after_replay, payments.entries) != (after_resume, recorded_on_resume):
        raise RuntimeError("Replay must not change a completed checkout outcome")

    checkout = Table(title="Resume after a charge, then replay after restocking")
    checkout.add_column("Delivery")
    checkout.add_column("Charges recorded")
    checkout.add_column("Refunds recorded")
    checkout.add_column("Final order state")
    checkout.add_row("Resume pending order, no stock", "1", "1", after_resume)
    checkout.add_row("Replay after reopening, stock available", "1", "1", after_replay)

    console = Console()
    console.print(rows)
    console.print(checkout)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] The outbox makes the intent to send "
        "recoverable. Payment keys protect the effects; the saved order state keeps a replay from making a new decision."
    )


if __name__ == "__main__":
    main()