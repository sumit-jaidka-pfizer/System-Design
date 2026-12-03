from collections.abc import Callable

from rich.console import Console
from rich.table import Table


def flat_fee(_weight_kg: int) -> int:
    return 500


def weight_fee(weight_kg: int) -> int:
    return 200 * weight_kg


def pickup_fee(_weight_kg: int) -> int:
    return 0


def total_with_branch(subtotal_cents: int, weight_kg: int, method: str) -> int:
    if method == "flat":
        fee_cents = flat_fee(weight_kg)
    elif method == "by weight":
        fee_cents = weight_fee(weight_kg)
    else:
        raise ValueError(f"Unknown shipping method: {method}")
    return subtotal_cents + fee_cents


def total_with_strategy(
    subtotal_cents: int, weight_kg: int, shipping_fee: Callable[[int], int]
) -> int:
    return subtotal_cents + shipping_fee(weight_kg)


def main() -> None:
    subtotal_cents = 2_000
    weight_kg = 3
    table = Table(title=f"One order: {subtotal_cents:,} cents, {weight_kg} kg")
    table.add_column("Shipping method")
    table.add_column("Original branch", justify="right")
    table.add_column("Passed-in rule", justify="right")

    for method, fee, expected_total in (
        ("flat", flat_fee, 2_500),
        ("by weight", weight_fee, 2_600),
    ):
        branch_total = total_with_branch(subtotal_cents, weight_kg, method)
        strategy_total = total_with_strategy(subtotal_cents, weight_kg, fee)
        assert branch_total == strategy_total == expected_total, method
        table.add_row(method, f"{branch_total:,}", f"{strategy_total:,}")

    pickup_total = total_with_strategy(subtotal_cents, weight_kg, pickup_fee)
    assert pickup_total == subtotal_cents
    try:
        total_with_branch(subtotal_cents, weight_kg, "pickup")
    except ValueError:
        table.add_row("pickup (new)", "Not handled", f"{pickup_total:,}")
    else:
        raise AssertionError("The original branch unexpectedly handles pickup")

    console = Console()
    console.print(table)
    console.print("\n[bold yellow]Key Architect Insight[/bold yellow]")
    console.print("Checkout can apply the chosen rule without knowing how it was selected.")


if __name__ == "__main__":
    main()