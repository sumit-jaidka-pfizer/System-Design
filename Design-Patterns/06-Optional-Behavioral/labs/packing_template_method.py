from abc import ABC, abstractmethod
from typing import final

from rich import print as rich_print
from rich.table import Table


def plan_with_branch(order_id: str, *, international: bool) -> tuple[str, ...]:
    steps = [f"scan {order_id}"]
    if international:
        steps.append("attach customs form")
    steps.append("seal")
    return tuple(steps)


class PackingWorkflow(ABC):
    @final
    def plan(self, order_id: str) -> tuple[str, ...]:
        return (f"scan {order_id}", *self.before_seal(), "seal")

    @abstractmethod
    def before_seal(self) -> tuple[str, ...]:
        raise NotImplementedError


class DomesticPacking(PackingWorkflow):
    def before_seal(self) -> tuple[str, ...]:
        return ()


class ExportPacking(PackingWorkflow):
    def before_seal(self) -> tuple[str, ...]:
        return ("attach customs form",)


def main() -> None:
    table = Table("Shipment", "Branch plan", "Template Method plan")
    for international, workflow, expected in (
        (False, DomesticPacking(), ("scan 101", "seal")),
        (True, ExportPacking(), ("scan 101", "attach customs form", "seal")),
    ):
        branch = plan_with_branch("101", international=international)
        template = workflow.plan("101")
        assert branch == template == expected
        table.add_row("Export" if international else "Domestic", " > ".join(branch), " > ".join(template))
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "The workflow owns step order; the subclass only fills an allowed slot.")


if __name__ == "__main__":
    main()