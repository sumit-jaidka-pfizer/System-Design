from dataclasses import dataclass
from typing import Literal

from rich import print as rich_print
from rich.table import Table


type Signal = Literal["paid", "reserved"]


class ShippingDesk:
    def __init__(self) -> None:
        self.jobs: list[str] = []

    def schedule(self, order_id: str) -> None:
        self.jobs.append(order_id)


class FulfillmentMediator:
    def __init__(self, shipping: ShippingDesk) -> None:
        self.shipping = shipping
        self.paid: set[str] = set()
        self.reserved: set[str] = set()
        self.scheduled: set[str] = set()

    def signal(self, order_id: str, signal: Signal) -> None:
        if signal == "paid":
            self.paid.add(order_id)
        else:
            self.reserved.add(order_id)
        if order_id in self.paid and order_id in self.reserved and order_id not in self.scheduled:
            self.shipping.schedule(order_id)
            self.scheduled.add(order_id)


@dataclass(frozen=True)
class PaymentDesk:
    mediator: FulfillmentMediator

    def confirmed(self, order_id: str) -> None:
        self.mediator.signal(order_id, "paid")


@dataclass(frozen=True)
class StockDesk:
    mediator: FulfillmentMediator

    def reserved(self, order_id: str) -> None:
        self.mediator.signal(order_id, "reserved")


def direct_payment_check(signals: tuple[Signal, ...]) -> list[str]:
    shipping = ShippingDesk()
    has_stock = False
    for signal in signals:
        if signal == "reserved":
            has_stock = True
        elif has_stock:
            shipping.schedule("101")
    return shipping.jobs


def with_mediator(signals: tuple[Signal, ...]) -> list[str]:
    shipping = ShippingDesk()
    mediator = FulfillmentMediator(shipping)
    payments, stock = PaymentDesk(mediator), StockDesk(mediator)
    for signal in signals:
        if signal == "paid":
            payments.confirmed("101")
        else:
            stock.reserved("101")
    return shipping.jobs


def main() -> None:
    scenarios: tuple[tuple[tuple[Signal, ...], int, int], ...] = (
        (("reserved", "paid"), 1, 1),
        (("paid", "reserved"), 0, 1),
        (("reserved", "paid", "paid"), 2, 1),
        (("paid",), 0, 0),
    )
    table = Table("Signals in order", "Jobs: payment checks stock", "Jobs: mediator")
    for signals, expected_direct, expected_mediated in scenarios:
        direct = direct_payment_check(signals)
        mediated = with_mediator(signals)
        assert direct == ["101"] * expected_direct
        assert mediated == ["101"] * expected_mediated
        table.add_row(", ".join(signals), str(len(direct)), str(len(mediated)))
    shipping = ShippingDesk()
    coordinator = FulfillmentMediator(shipping)
    coordinator.signal("101", "paid")
    coordinator.signal("102", "reserved")
    assert not shipping.jobs
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "Both desks can report facts; one coordinator owns the rule that combines them.")


if __name__ == "__main__":
    main()