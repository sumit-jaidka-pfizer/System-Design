from collections.abc import Callable

from rich import print as rich_print
from rich.table import Table


type Listener = Callable[[str], None]


def notify_directly(order_id: str, receipt: Listener, packing: Listener) -> None:
    receipt(order_id)
    packing(order_id)


class PaidOrders:
    def __init__(self) -> None:
        self.listeners: dict[str, Listener] = {}

    def subscribe(self, name: str, listener: Listener) -> None:
        self.listeners[name] = listener

    def publish(self, order_id: str, *, continue_on_error: bool) -> list[str]:
        failed = []
        for name, listener in self.listeners.items():
            try:
                listener(order_id)
            except RuntimeError:
                if not continue_on_error:
                    raise
                failed.append(name)
        return failed


def simulate(mode: str, *, receipt_fails: bool) -> tuple[list[str], list[str]]:
    trace: list[str] = []

    def receipt(order_id: str) -> None:
        trace.append(f"receipt {order_id}")
        if receipt_fails:
            raise RuntimeError("Receipt system unavailable")

    def packing(order_id: str) -> None:
        trace.append(f"packing {order_id}")

    try:
        if mode == "direct":
            notify_directly("101", receipt, packing)
            return trace, []
        paid = PaidOrders()
        paid.subscribe("receipt", receipt)
        paid.subscribe("packing", packing)
        return trace, paid.publish("101", continue_on_error=(mode == "isolate"))
    except RuntimeError:
        return trace, ["error propagated"]


def main() -> None:
    assert simulate("direct", receipt_fails=False) == simulate("isolate", receipt_fails=False)
    table = Table("Dispatch with receipt failure", "Attempted listeners", "Reported failure")
    for mode, expected in (
        ("direct", (["receipt 101"], ["error propagated"])),
        ("stop", (["receipt 101"], ["error propagated"])),
        ("isolate", (["receipt 101", "packing 101"], ["receipt"])),
    ):
        observed = simulate(mode, receipt_fails=True)
        assert observed == expected
        trace, failed = observed
        table.add_row(mode, ", ".join(trace), ", ".join(failed))
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "Subscribers make reactions pluggable; delivery and failure behavior still need a policy.")


if __name__ == "__main__":
    main()