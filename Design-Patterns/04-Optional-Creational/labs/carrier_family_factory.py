from dataclasses import dataclass
from typing import Protocol

from rich import print as rich_print
from rich.table import Table


@dataclass(frozen=True)
class LabelFormatter:
    prefix: str

    def format_label(self, order_id: str) -> str:
        return f"{self.prefix}:{order_id}"


@dataclass(frozen=True)
class TrackingLink:
    base_url: str

    def for_order(self, order_id: str) -> str:
        return f"{self.base_url}/{order_id}"


class CarrierFactory(Protocol):
    def create_label(self) -> LabelFormatter: ...

    def create_tracking(self) -> TrackingLink: ...


class LocalFactory:
    def create_label(self) -> LabelFormatter:
        return LabelFormatter("LOCAL")

    def create_tracking(self) -> TrackingLink:
        return TrackingLink("https://local.example/track")


class PartnerFactory:
    def create_label(self) -> LabelFormatter:
        return LabelFormatter("PARTNER")

    def create_tracking(self) -> TrackingLink:
        return TrackingLink("https://partner.example/track")


def shipment_artifacts(order_id: str, factory: CarrierFactory) -> tuple[str, str]:
    return factory.create_label().format_label(order_id), factory.create_tracking().for_order(order_id)


def main() -> None:
    mixed = (LabelFormatter("LOCAL").format_label("101"),
             TrackingLink("https://partner.example/track").for_order("101"))
    local = shipment_artifacts("101", LocalFactory())
    partner = shipment_artifacts("101", PartnerFactory())
    assert local == ("LOCAL:101", "https://local.example/track/101")
    assert partner == ("PARTNER:101", "https://partner.example/track/101")
    assert mixed == (local[0], partner[1]) and mixed not in (local, partner)

    table = Table("Creation choice", "Label", "Tracking link")
    table.add_row("Independent (mixed)", *mixed)
    table.add_row("Local family", *local)
    table.add_row("Partner family", *partner)
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "Choose a compatible family once instead of remembering to coordinate each product.")


if __name__ == "__main__":
    main()