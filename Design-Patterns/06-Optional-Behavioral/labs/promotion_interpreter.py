from dataclasses import dataclass
from typing import Protocol

from rich import print as rich_print
from rich.table import Table


@dataclass(frozen=True)
class Order:
    subtotal_cents: int
    pickup: bool
    member: bool


class Rule(Protocol):
    def matches(self, order: Order) -> bool: ...


@dataclass(frozen=True)
class AtLeast:
    cents: int

    def matches(self, order: Order) -> bool:
        return order.subtotal_cents >= self.cents


class Pickup:
    def matches(self, order: Order) -> bool:
        return order.pickup


class Member:
    def matches(self, order: Order) -> bool:
        return order.member


@dataclass(frozen=True)
class And:
    left: Rule
    right: Rule

    def matches(self, order: Order) -> bool:
        return self.left.matches(order) and self.right.matches(order)


@dataclass(frozen=True)
class Or:
    left: Rule
    right: Rule

    def matches(self, order: Order) -> bool:
        return self.left.matches(order) or self.right.matches(order)


def direct_rule(order: Order) -> bool:
    return order.subtotal_cents >= 2_000 and (order.pickup or order.member)


def main() -> None:
    promotion = And(AtLeast(2_000), Or(Pickup(), Member()))
    table = Table("Subtotal (cents)", "Pickup", "Member", "Direct rule", "Rule tree")
    for order, expected in (
        (Order(1_999, True, True), False),
        (Order(2_000, False, False), False),
        (Order(2_000, True, False), True),
        (Order(2_500, False, True), True),
    ):
        direct = direct_rule(order)
        interpreted = promotion.matches(order)
        assert direct == interpreted == expected
        table.add_row(str(order.subtotal_cents), str(order.pickup), str(order.member),
                      str(direct), str(interpreted))
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "A small set of rule nodes can represent many policies with explicit grouping.")


if __name__ == "__main__":
    main()