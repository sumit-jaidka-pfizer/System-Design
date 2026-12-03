from dataclasses import dataclass

from rich import print as rich_print
from rich.table import Table


@dataclass(frozen=True)
class Order:
    order_id: str
    item: str
    subtotal_cents: int


class Stock:
    def __init__(self) -> None:
        self.available = {"book": 1}

    def reserve(self, item: str) -> None:
        if self.available.get(item, 0) < 1:
            raise ValueError(f"Out of stock: {item}")
        self.available[item] -= 1


def price(order: Order) -> int:
    return order.subtotal_cents + 500


class Checkout:
    def __init__(self, stock: Stock, receipts: dict[str, int]) -> None:
        self.stock = stock
        self.receipts = receipts

    def place_order(self, order: Order) -> int:
        total = price(order)
        self.stock.reserve(order.item)
        self.receipts[order.order_id] = total
        return total


def main() -> None:
    order = Order("101", "book", 2_000)
    manual_stock = Stock()
    manual_receipts: dict[str, int] = {}
    manual_total = price(order)
    manual_stock.reserve(order.item)
    manual_receipts[order.order_id] = manual_total

    facade_stock = Stock()
    facade_receipts: dict[str, int] = {}
    checkout = Checkout(facade_stock, facade_receipts)
    facade_total = checkout.place_order(order)
    assert facade_total == manual_total == 2_500
    assert facade_receipts == manual_receipts == {"101": 2_500}
    assert facade_stock.available == manual_stock.available == {"book": 0}

    try:
        checkout.place_order(Order("102", "book", 2_000))
    except ValueError:
        assert "102" not in facade_receipts
    else:
        raise AssertionError("Sold-out item was accepted")

    table = Table("Caller experience", "Subsystem steps caller sequences", "Stored total (cents)")
    table.add_row("Direct calls", "Price, reserve, record", str(manual_total))
    table.add_row("Facade", "None: call place_order", str(facade_total))
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "The caller asks for an order, not a series of subsystem calls.")


if __name__ == "__main__":
    main()