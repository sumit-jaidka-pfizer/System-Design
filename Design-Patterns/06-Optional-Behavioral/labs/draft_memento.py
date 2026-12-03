from dataclasses import dataclass

from rich import print as rich_print
from rich.table import Table


@dataclass(frozen=True)
class DraftSnapshot:
    items: tuple[str, ...]
    note: str


@dataclass
class Draft:
    items: list[str]
    note: str = ""

    def save(self) -> DraftSnapshot:
        return DraftSnapshot(tuple(self.items), self.note)

    def restore(self, snapshot: DraftSnapshot) -> None:
        self.items = list(snapshot.items)
        self.note = snapshot.note


def main() -> None:
    draft = Draft(["book"])
    saved_reference = draft
    history = [draft.save()]
    original_snapshot = history[-1]
    draft.items.append("card")
    draft.note = "Gift"

    via_reference = (tuple(saved_reference.items), saved_reference.note)
    assert saved_reference is draft and via_reference == (("book", "card"), "Gift")
    draft.restore(history.pop())
    via_snapshot = (tuple(draft.items), draft.note)
    assert via_snapshot == (("book",), "")
    draft.items.append("wrap")
    assert original_snapshot.items == ("book",)

    table = Table("What was saved", "Items recovered", "Note recovered")
    table.add_row("Reference to draft", ", ".join(via_reference[0]), via_reference[1])
    table.add_row("Memento", ", ".join(via_snapshot[0]), via_snapshot[1] or "(empty)")
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "The draft owns how it saves and restores; history only keeps the snapshot.")


if __name__ == "__main__":
    main()