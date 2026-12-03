from argparse import ArgumentParser
from collections.abc import Callable, Mapping

from rich import print as rich_print
from rich.table import Table


type ShippingFee = Callable[[int], int]
type Checkout = Callable[[int, int, str], int]


def flat_fee(_weight_kg: int) -> int:
    return 500


def weight_fee(weight_kg: int) -> int:
    return 200 * weight_kg


def pickup_fee(_weight_kg: int) -> int:
    return 0


def baseline_total(subtotal_cents: int, weight_kg: int, method: str) -> int:
    if method == "flat":
        return subtotal_cents + flat_fee(weight_kg)
    if method == "by weight":
        return subtotal_cents + weight_fee(weight_kg)
    if method == "pickup":
        return subtotal_cents + pickup_fee(weight_kg)
    raise ValueError(f"Unknown shipping method: {method}")


def partner_contract_fee(weight_kg: int) -> int:
    return 700 if weight_kg <= 5 else 1_100


class PartnerCarrier:
    def estimate(self, mass_grams: int) -> dict[str, int]:
        return {"fee_cents": 120 + mass_grams // 10}


class PartnerQuote:
    def __init__(self, carrier: PartnerCarrier) -> None:
        self.carrier = carrier

    def quote(self, weight_kg: int) -> int:
        return self.carrier.estimate(weight_kg * 1_000)["fee_cents"]


def total_with_fee(subtotal_cents: int, weight_kg: int, fee: ShippingFee) -> int:
    return subtotal_cents + fee(weight_kg)


def build_checkout(fees: Mapping[str, ShippingFee]) -> Checkout:
    def total(subtotal_cents: int, weight_kg: int, method: str) -> int:
        fee = fees.get(method)
        if fee is None:
            raise ValueError(f"Unknown shipping method: {method}")
        return total_with_fee(subtotal_cents, weight_kg, fee)

    return total


def reference_checkout() -> Checkout:
    return build_checkout({
        "flat": flat_fee,
        "by weight": weight_fee,
        "pickup": pickup_fee,
        "partner contract": partner_contract_fee,
        "partner carrier": PartnerQuote(PartnerCarrier()).quote,
    })


def outcome(checkout: Checkout, weight_kg: int, method: str) -> int | str:
    try:
        return checkout(2_000, weight_kg, method)
    except ValueError as error:
        if str(error) != f"Unknown shipping method: {method}":
            raise
        return "Unknown method"


def main() -> None:
    parser = ArgumentParser(description="Compare a checkout baseline and a pattern-based refactor.")
    parser.add_argument("--baseline-only", action="store_true", help="Run before attempting the refactor.")
    args = parser.parse_args()
    reference = None if args.baseline_only else reference_checkout()
    table = Table("Shipping option", "Weight (kg)", "Baseline (cents)", "Reference (cents)")
    for method, weight, expected_old, expected_new in (
        ("flat", 3, 2_500, 2_500),
        ("by weight", 3, 2_600, 2_600),
        ("pickup", 3, 2_000, 2_000),
        ("unlisted", 3, "Unknown method", "Unknown method"),
        ("partner contract", 5, "Unknown method", 2_700),
        ("partner contract", 6, "Unknown method", 3_100),
        ("partner carrier", 3, "Unknown method", 2_420),
    ):
        before = outcome(baseline_total, weight, method)
        assert before == expected_old, method
        after = "Not run"
        if reference is not None:
            observed = outcome(reference, weight, method)
            assert observed == expected_new, method
            after = str(observed)
        table.add_row(method, str(weight), str(before), after)
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "Protect existing behavior first. Change policy selection and carrier translation separately.")


if __name__ == "__main__":
    main()