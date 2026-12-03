from collections.abc import Callable
from dataclasses import dataclass

from rich import print as rich_print
from rich.table import Table


@dataclass(frozen=True)
class Order:
    flagged: bool
    in_stock: bool
    postal_code: str


def fraud_check(order: Order) -> str | None:
    return "manual review" if order.flagged else None


def stock_check(order: Order) -> str | None:
    return None if order.in_stock else "out of stock"


def address_check(order: Order) -> str | None:
    return None if order.postal_code.strip() else "missing postal code"


type Check = Callable[[Order], str | None]
CHECKS: tuple[tuple[str, Check], ...] = (
    ("fraud", fraud_check), ("stock", stock_check), ("address", address_check)
)


def evaluate(
    order: Order, checks: tuple[tuple[str, Check], ...], *, stop_on_rejection: bool
) -> tuple[list[str], list[str]]:
    visited = []
    reasons = []
    for name, check in checks:
        visited.append(name)
        reason = check(order)
        if reason is not None:
            reasons.append(reason)
            if stop_on_rejection:
                break
    return visited, reasons


def main() -> None:
    table = Table("Order", "Collect all: checks / errors", "Stop on first: checks / errors")
    for name, order, expected in (
        ("Flagged, unavailable, no ZIP", Order(True, False, ""), (["fraud"], ["manual review"])),
        ("Missing address only", Order(False, True, ""), (["fraud", "stock", "address"], ["missing postal code"])),
        ("Eligible", Order(False, True, "10001"), (["fraud", "stock", "address"], [])),
    ):
        all_visited, all_reasons = evaluate(order, CHECKS, stop_on_rejection=False)
        visited, reasons = evaluate(order, CHECKS, stop_on_rejection=True)
        assert (visited, reasons) == expected and len(all_visited) == 3
        assert reasons == all_reasons[:1]
        if order.flagged:
            assert all_reasons == ["manual review", "out of stock", "missing postal code"]
        table.add_row(name, f"{len(all_visited)} / {len(all_reasons)}", f"{len(visited)} / {len(reasons)}")
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "Short-circuiting avoids later checks but hides any errors they would find.")


if __name__ == "__main__":
    main()