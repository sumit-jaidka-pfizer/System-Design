from abc import ABC, abstractmethod
from typing import Protocol

from rich import print as rich_print
from rich.table import Table


class LabelFormatter(Protocol):
    def format_label(self, order_id: str) -> str: ...


class LocalLabel:
    def format_label(self, order_id: str) -> str:
        return f"LOCAL:{order_id}"


class PartnerLabel:
    def format_label(self, order_id: str) -> str:
        return f"PARTNER/{order_id}"


def make_formatter(carrier: str) -> LabelFormatter:
    if carrier == "local":
        return LocalLabel()
    if carrier == "partner":
        return PartnerLabel()
    raise ValueError(f"Unknown carrier: {carrier}")


def render_label(order_id: str, formatter: LabelFormatter) -> str:
    return formatter.format_label(order_id.strip())


class LabelWorkflow(ABC):
    def run(self, order_id: str) -> str:
        return render_label(order_id, self.create_formatter())

    @abstractmethod
    def create_formatter(self) -> LabelFormatter:
        raise NotImplementedError


class LocalWorkflow(LabelWorkflow):
    def create_formatter(self) -> LabelFormatter:
        return LocalLabel()


class PartnerWorkflow(LabelWorkflow):
    def create_formatter(self) -> LabelFormatter:
        return PartnerLabel()


def main() -> None:
    table = Table("Carrier", "Factory function", "Factory Method")
    for carrier, workflow, expected in (
        ("local", LocalWorkflow(), "LOCAL:101"),
        ("partner", PartnerWorkflow(), "PARTNER/101"),
    ):
        by_function = render_label(" 101 ", make_formatter(carrier))
        by_hook = workflow.run(" 101 ")
        assert by_function == by_hook == expected
        table.add_row(carrier, by_function, by_hook)
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "Keep the workflow fixed; make creation a hook only when extensions need it.")


if __name__ == "__main__":
    main()