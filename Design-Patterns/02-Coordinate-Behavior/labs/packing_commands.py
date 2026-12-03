from collections import deque
from dataclasses import dataclass
from typing import Protocol

from rich import print as rich_print
from rich.table import Table


class OrderDesk:
    def __init__(self) -> None:
        self.history: list[str] = []

    def pack(self, order_id: str) -> None:
        self.history.append(f"packed {order_id}")

    def print_receipt(self, order_id: str) -> None:
        self.history.append(f"receipt {order_id}")


class Command(Protocol):
    def execute(self) -> None: ...


@dataclass(frozen=True)
class PackOrder:
    desk: OrderDesk
    order_id: str

    def execute(self) -> None:
        self.desk.pack(self.order_id)


@dataclass(frozen=True)
class PrintReceipt:
    desk: OrderDesk
    order_id: str

    def execute(self) -> None:
        self.desk.print_receipt(self.order_id)


def drain(pending: deque[Command]) -> None:
    while pending:
        pending.popleft().execute()


def main() -> None:
    direct = OrderDesk()
    direct.pack("101")
    direct.print_receipt("101")

    deferred = OrderDesk()
    pending: deque[Command] = deque((PackOrder(deferred, "101"), PrintReceipt(deferred, "101")))
    before = len(deferred.history)
    assert before == 0 and len(pending) == 2
    drain(pending)
    assert not pending
    assert direct.history == deferred.history == ["packed 101", "receipt 101"]

    table = Table("Approach", "Effects before worker runs", "Final trace")
    table.add_row("Direct calls", str(len(direct.history)), ", ".join(direct.history))
    table.add_row("Queued commands", str(before), ", ".join(deferred.history))
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "The worker runs a request without knowing which kind of work it contains.")


if __name__ == "__main__":
    main()