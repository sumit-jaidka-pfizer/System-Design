from dataclasses import dataclass, field
from typing import Protocol

from rich import print as rich_print
from rich.table import Table


TRANSITIONS = {
    ("pending", "pay"): "paid",
    ("pending", "cancel"): "cancelled",
    ("paid", "ship"): "shipped",
    ("paid", "cancel"): "cancelled",
}


class OrderState(Protocol):
    name: str

    def apply(self, action: str) -> OrderState: ...


class Pending:
    name = "pending"

    def apply(self, action: str) -> OrderState:
        if action == "pay":
            return Paid()
        if action == "cancel":
            return Terminal("cancelled")
        raise ValueError(f"Cannot {action} while {self.name}")


class Paid:
    name = "paid"

    def apply(self, action: str) -> OrderState:
        if action == "ship":
            return Terminal("shipped")
        if action == "cancel":
            return Terminal("cancelled")
        raise ValueError(f"Cannot {action} while {self.name}")


@dataclass
class Terminal:
    name: str

    def apply(self, action: str) -> OrderState:
        raise ValueError(f"Cannot {action} while {self.name}")


@dataclass
class Order:
    state: OrderState = field(default_factory=Pending)

    def apply(self, action: str) -> str:
        self.state = self.state.apply(action)
        return self.state.name


def follow_table(actions: tuple[str, ...]) -> list[str]:
    status = "pending"
    trace = []
    for action in actions:
        next_status = TRANSITIONS.get((status, action))
        if next_status is None:
            trace.append(f"rejected ({status})")
        else:
            status = next_status
            trace.append(status)
    return trace


def follow_objects(actions: tuple[str, ...]) -> list[str]:
    order = Order()
    trace = []
    for action in actions:
        try:
            trace.append(order.apply(action))
        except ValueError:
            trace.append(f"rejected ({order.state.name})")
    return trace


def main() -> None:
    table = Table("Actions", "Transition table", "State objects")
    for actions, expected in (
        (("ship", "pay", "ship", "cancel"), ["rejected (pending)", "paid", "shipped", "rejected (shipped)"]),
        (("cancel", "pay"), ["cancelled", "rejected (cancelled)"]),
        (("pay", "cancel"), ["paid", "cancelled"]),
    ):
        by_table = follow_table(actions)
        by_object = follow_objects(actions)
        assert by_table == by_object == expected
        table.add_row(", ".join(actions), ", ".join(by_table), ", ".join(by_object))
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "Use a table for simple transitions; objects give state-specific behavior a home.")


if __name__ == "__main__":
    main()