from dataclasses import dataclass
from typing import Protocol

from rich import print as rich_print
from rich.table import Table


class LineVisitor(Protocol):
    def visit_book(self, book: Book) -> int: ...

    def visit_gift_card(self, gift_card: GiftCard) -> int: ...


@dataclass(frozen=True)
class Book:
    price_cents: int

    def accept(self, visitor: LineVisitor) -> int:
        return visitor.visit_book(self)


@dataclass(frozen=True)
class GiftCard:
    value_cents: int

    def accept(self, visitor: LineVisitor) -> int:
        return visitor.visit_gift_card(self)


type Line = Book | GiftCard


class TaxableSubtotal:
    def visit_book(self, book: Book) -> int:
        return book.price_cents

    def visit_gift_card(self, gift_card: GiftCard) -> int:
        return 0


class PhysicalItems:
    def visit_book(self, book: Book) -> int:
        return 1

    def visit_gift_card(self, gift_card: GiftCard) -> int:
        return 0


def report(lines: tuple[Line, ...], visitor: LineVisitor) -> int:
    return sum(line.accept(visitor) for line in lines)


def main() -> None:
    lines: tuple[Line, ...] = (Book(1_200), GiftCard(5_000), Book(800))
    tax_by_type = sum(line.price_cents for line in lines if isinstance(line, Book))
    physical_by_type = sum(isinstance(line, Book) for line in lines)
    tax_by_visitor = report(lines, TaxableSubtotal())
    physical_by_visitor = report(lines, PhysicalItems())
    assert tax_by_visitor == tax_by_type == 2_000
    assert physical_by_visitor == physical_by_type == 2
    assert report((GiftCard(5_000),), TaxableSubtotal()) == 0

    table = Table("Report", "Explicit type checks", "Visitor")
    table.add_row("Taxable subtotal (cents)", str(tax_by_type), str(tax_by_visitor))
    table.add_row("Physical items", str(physical_by_type), str(physical_by_visitor))
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "Visitors make new operations easier to add when item types change rarely.")


if __name__ == "__main__":
    main()