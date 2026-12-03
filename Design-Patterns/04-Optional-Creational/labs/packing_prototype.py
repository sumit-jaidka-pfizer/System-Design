from copy import copy, deepcopy
from dataclasses import dataclass

from rich import print as rich_print
from rich.table import Table


@dataclass
class PackingTemplate:
    service: str
    steps: list[str]

    def clone(self) -> PackingTemplate:
        return deepcopy(self)


def main() -> None:
    shallow_source = PackingTemplate("domestic", ["scan item", "seal box"])
    shallow = copy(shallow_source)
    shallow.steps.insert(1, "add gift note")

    prototype = PackingTemplate("domestic", ["scan item", "seal box"])
    cloned = prototype.clone()
    cloned.steps.insert(1, "add gift note")

    assert shallow is not shallow_source and shallow.steps is shallow_source.steps
    assert shallow.steps == cloned.steps == ["scan item", "add gift note", "seal box"]
    assert cloned.steps is not prototype.steps and prototype.steps == ["scan item", "seal box"]

    table = Table("Copy style", "Template after edit", "Order copy after edit")
    table.add_row("Shallow copy", ", ".join(shallow_source.steps), ", ".join(shallow.steps))
    table.add_row("Independent clone", ", ".join(prototype.steps), ", ".join(cloned.steps))
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "An independent outer object does not imply independent contents.")


if __name__ == "__main__":
    main()