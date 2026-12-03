from dataclasses import dataclass
from typing import Self

from rich import print as rich_print
from rich.table import Table


@dataclass(frozen=True)
class Shipment:
    order_id: str
    postal_code: str
    items: tuple[str, ...]
    note: str | None = None

    def __post_init__(self) -> None:
        if not self.postal_code.strip() or not self.items:
            raise ValueError("Shipment needs a destination and at least one item")


class ShipmentBuilder:
    def __init__(self, order_id: str) -> None:
        self.order_id = order_id
        self.postal_code = ""
        self.items: list[str] = []
        self.note: str | None = None

    def to(self, postal_code: str) -> Self:
        self.postal_code = postal_code
        return self

    def add_item(self, item: str) -> Self:
        self.items.append(item)
        return self

    def with_note(self, note: str) -> Self:
        self.note = note
        return self

    def build(self) -> Shipment:
        return Shipment(self.order_id, self.postal_code, tuple(self.items), self.note)


def main() -> None:
    direct = Shipment("101", "10001", ("book",), "Gift")
    builder = ShipmentBuilder("101").to("10001").add_item("book").with_note("Gift")
    first = builder.build()
    second = builder.add_item("card").build()
    assert first == direct and first.items == ("book",)
    assert second.items == ("book", "card")
    try:
        ShipmentBuilder("102").add_item("book").build()
    except ValueError:
        incomplete = "Rejected at build"
    else:
        raise AssertionError("An incomplete shipment was accepted")

    table = Table("Approach", "Result")
    table.add_row("Direct constructor", ", ".join(direct.items))
    table.add_row("First build after builder was edited", ", ".join(first.items))
    table.add_row("Second build", ", ".join(second.items))
    table.add_row("No destination", incomplete)
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "The draft can be mutable; each completed shipment holds its own fixed item list.")


if __name__ == "__main__":
    main()