import json
from dataclasses import dataclass
from typing import Protocol

from rich import print as rich_print
from rich.table import Table


def fixed_pair(kind: str, output: str, order_id: str, total_cents: int) -> str:
    if (kind, output) == ("label", "text"):
        return f"label: box for {order_id}"
    if (kind, output) == ("label", "json"):
        return json.dumps({"kind": "label", "body": f"box for {order_id}"})
    if (kind, output) == ("receipt", "text"):
        return f"receipt: {order_id} paid {total_cents} cents"
    if (kind, output) == ("receipt", "json"):
        return json.dumps({"kind": "receipt", "body": f"{order_id} paid {total_cents} cents"})
    raise ValueError(f"Unsupported pair: {(kind, output)}")


class Exporter(Protocol):
    def render(self, kind: str, body: str) -> str: ...


class TextExporter:
    def render(self, kind: str, body: str) -> str:
        return f"{kind}: {body}"


class JsonExporter:
    def render(self, kind: str, body: str) -> str:
        return json.dumps({"kind": kind, "body": body})


@dataclass(frozen=True)
class Label:
    exporter: Exporter

    def for_order(self, order_id: str) -> str:
        return self.exporter.render("label", f"box for {order_id}")


@dataclass(frozen=True)
class Receipt:
    exporter: Exporter

    def for_order(self, order_id: str, total_cents: int) -> str:
        return self.exporter.render("receipt", f"{order_id} paid {total_cents} cents")


def main() -> None:
    table = Table("Format", "Label", "Receipt")
    exporters: dict[str, Exporter] = {"text": TextExporter(), "json": JsonExporter()}
    for output, exporter in exporters.items():
        label = Label(exporter).for_order("101")
        receipt = Receipt(exporter).for_order("101", 2_500)
        assert label == fixed_pair("label", output, "101", 2_500)
        assert receipt == fixed_pair("receipt", output, "101", 2_500)
        table.add_row(output, label, receipt)
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "Document content and output format can grow without repeating each other.")


if __name__ == "__main__":
    main()