from dataclasses import dataclass
from typing import Protocol

from rich.console import Console
from rich.table import Table


@dataclass(frozen=True)
class Order:
    subtotal_cents: int
    weight_kg: int


class QuoteSource(Protocol):
    def quote(self, weight_kg: int) -> int: ...


class RateCard:
    def quote(self, weight_kg: int) -> int:
        return 200 * weight_kg


class FakeQuotes:
    def __init__(self) -> None:
        self.weights: list[int] = []

    def quote(self, weight_kg: int) -> int:
        self.weights.append(weight_kg)
        return 125


def fixed_checkout(order: Order) -> int:
    return order.subtotal_cents + RateCard().quote(order.weight_kg)


@dataclass(frozen=True)
class Checkout:
    quotes: QuoteSource

    def total(self, order: Order) -> int:
        return order.subtotal_cents + self.quotes.quote(order.weight_kg)


def main() -> None:
    order = Order(2_000, 3)
    fixed_total = fixed_checkout(order)
    composed_total = Checkout(RateCard()).total(order)
    fake = FakeQuotes()
    test_total = Checkout(fake).total(order)
    assert fixed_total == composed_total == 2_600
    assert test_total == 2_125 and fake.weights == [3]

    table = Table("Quote source", "Created inside checkout", "Stored collaborator")
    table.add_row("Rate card", str(fixed_total), str(composed_total))
    table.add_row("Test fake", "Not a parameter", str(test_total))
    console = Console()
    console.print(table)
    console.print("[bold yellow]Key Architect Insight[/bold yellow]: "
                  "Choose the collaborator when wiring checkout; keep totaling the order the same.")


if __name__ == "__main__":
    main()