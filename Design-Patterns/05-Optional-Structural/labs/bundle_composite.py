from dataclasses import dataclass
from typing import Protocol

from rich import print as rich_print
from rich.table import Table


class Priced(Protocol):
    def cost_cents(self) -> int: ...


@dataclass(frozen=True)
class Item:
    price_cents: int

    def cost_cents(self) -> int:
        return self.price_cents


@dataclass(frozen=True)
class Bundle:
    children: tuple[Priced, ...]

    def cost_cents(self) -> int:
        return sum(child.cost_cents() for child in self.children)


def main() -> None:
    book = Item(1_200)
    card = Item(300)
    wrap = Item(100)
    inner = Bundle((card, wrap))
    gift_box = Bundle((book, inner))
    leaves = (book, card, wrap)
    manual = sum(item.cost_cents() for item in leaves)
    nested = gift_box.cost_cents()
    assert manual == nested == 1_600
    assert inner.cost_cents() == 400 and Bundle(()).cost_cents() == 0
    assert Bundle((card, card)).cost_cents() == 600

    table = Table("Pricing input", "Total (cents)")
    table.add_row("Known flat list of items", str(manual))
    table.add_row("Gift box containing another bundle", str(nested))
    table.add_row("Empty bundle", str(Bundle(()).cost_cents()))
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "Ask every part the same question; each bundle asks its own children.")


if __name__ == "__main__":
    main()