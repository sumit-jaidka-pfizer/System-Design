from collections.abc import Callable

from rich import print as rich_print
from rich.table import Table


type ShippingFee = Callable[[int], int]


def weight_fee(weight_kg: int) -> int:
    return 200 * weight_kg


class CountedFee:
    def __init__(self, wrapped: ShippingFee) -> None:
        self.wrapped = wrapped
        self.calls = 0

    def __call__(self, weight_kg: int) -> int:
        self.calls += 1
        return self.wrapped(weight_kg)


def checkout_total(subtotal_cents: int, weight_kg: int, fee: ShippingFee) -> int:
    return subtotal_cents + fee(weight_kg)


def main() -> None:
    counted = CountedFee(weight_fee)
    weights = (3, 5)
    plain = [checkout_total(2_000, weight, weight_fee) for weight in weights]
    decorated = [checkout_total(2_000, weight, counted) for weight in weights]
    assert plain == decorated == [2_600, 3_000]
    assert counted.calls == 2
    table = Table("Variant", "Totals (cents)", "Fee attempts recorded")
    table.add_row("Plain rule", str(plain), "Not recorded")
    table.add_row("Counting wrapper", str(decorated), str(counted.calls))
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "The wrapper adds a responsibility while checkout calls the same interface.")


if __name__ == "__main__":
    main()