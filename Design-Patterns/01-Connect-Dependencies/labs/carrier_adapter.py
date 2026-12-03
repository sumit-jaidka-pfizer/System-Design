from typing import Protocol, TypedDict

from rich import print as rich_print
from rich.table import Table


class QuoteSource(Protocol):
    def quote(self, weight_kg: int) -> int: ...


class LocalCarrier:
    def quote(self, weight_kg: int) -> int:
        return weight_kg * 180


class PartnerReply(TypedDict):
    fee_cents: int


class PartnerCarrier:
    def estimate(self, mass_grams: int) -> PartnerReply:
        return {"fee_cents": 90 + mass_grams // 10}


class PartnerAdapter:
    def __init__(self, partner: PartnerCarrier) -> None:
        self.partner = partner

    def quote(self, weight_kg: int) -> int:
        return self.partner.estimate(weight_kg * 1_000)["fee_cents"]


def total_with_branches(
    subtotal_cents: int, weight_kg: int, carrier: LocalCarrier | PartnerCarrier
) -> int:
    if isinstance(carrier, LocalCarrier):
        fee_cents = carrier.quote(weight_kg)
    else:
        fee_cents = carrier.estimate(weight_kg * 1_000)["fee_cents"]
    return subtotal_cents + fee_cents


def total_with_quote(subtotal_cents: int, weight_kg: int, carrier: QuoteSource) -> int:
    return subtotal_cents + carrier.quote(weight_kg)


def main() -> None:
    local = LocalCarrier()
    partner = PartnerCarrier()
    table = Table("Carrier (3 kg)", "Branch total (cents)", "Common interface (cents)")
    for name, raw, compatible, expected in (
        ("Local", local, local, 2_540),
        ("Partner", partner, PartnerAdapter(partner), 2_390),
    ):
        branch_total = total_with_branches(2_000, 3, raw)
        adapted_total = total_with_quote(2_000, 3, compatible)
        assert branch_total == adapted_total == expected
        table.add_row(name, str(branch_total), str(adapted_total))
    assert partner.estimate(3)["fee_cents"] != PartnerAdapter(partner).quote(3)
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "The adapter owns the unit and reply conversion, not the pricing policy.")


if __name__ == "__main__":
    main()