from dataclasses import dataclass

from rich import print as rich_print
from rich.table import Table


SPECS = {"book": ("Book", 1_200), "card": ("Card", 300)}


@dataclass(frozen=True)
class Product:
    name: str
    unit_price_cents: int


@dataclass(frozen=True)
class OrderLine:
    product: Product
    quantity: int

    def cost_cents(self) -> int:
        return self.product.unit_price_cents * self.quantity


class Catalog:
    def __init__(self) -> None:
        self.products: dict[str, Product] = {}

    def get(self, sku: str) -> Product:
        if sku not in self.products:
            self.products[sku] = Product(*SPECS[sku])
        return self.products[sku]


def distinct_products(lines: list[OrderLine]) -> int:
    return len({id(line.product) for line in lines})


def main() -> None:
    inputs = (("book", 1), ("book", 2), ("card", 1), ("book", 1), ("card", 3), ("card", 2))
    fresh = [OrderLine(Product(*SPECS[sku]), quantity) for sku, quantity in inputs]
    catalog = Catalog()
    shared = [OrderLine(catalog.get(sku), quantity) for sku, quantity in inputs]
    assert fresh == shared
    assert (distinct_products(fresh), distinct_products(shared)) == (6, 2)
    assert sum(line.cost_cents() for line in shared) == 6_600
    assert shared[0].product is shared[1].product and shared[0].quantity != shared[1].quantity

    table = Table("Representation", "Order lines", "Distinct product objects", "Total (cents)")
    for name, lines in (("Copy product per line", fresh), ("Share by SKU", shared)):
        table.add_row(name, str(len(lines)), str(distinct_products(lines)),
                      str(sum(line.cost_cents() for line in lines)))
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "Share immutable product data and keep order-specific quantity separate.")


if __name__ == "__main__":
    main()