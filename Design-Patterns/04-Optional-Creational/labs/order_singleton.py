from dataclasses import dataclass
from typing import ClassVar, final

from rich import print as rich_print
from rich.table import Table


@dataclass
class Sequence:
    last_number: int = 0

    def next_id(self) -> int:
        self.last_number += 1
        return self.last_number


@final
class SingletonSequence:
    _instance: ClassVar[SingletonSequence | None] = None
    sequence: Sequence

    def __new__(cls) -> SingletonSequence:
        if cls._instance is None:
            instance = super().__new__(cls)
            instance.sequence = Sequence()
            cls._instance = instance
        return cls._instance

    def next_id(self) -> int:
        return self.sequence.next_id()


def issue_id(sequence: Sequence) -> int:
    return sequence.next_id()


def main() -> None:
    first_global = SingletonSequence()
    second_global = SingletonSequence()
    assert first_global is second_global
    global_ids = (first_global.next_id(), second_global.next_id())

    shared = Sequence()
    wired_ids = (issue_id(shared), issue_id(shared))
    independent_id = issue_id(Sequence())
    assert global_ids == wired_ids == (1, 2)
    assert independent_id == 1

    table = Table("Wiring", "Two desks together", "Fresh sequence without reset")
    table.add_row("Singleton lookup", str(global_ids), "Not through this constructor")
    table.add_row("Pass shared instance explicitly", str(wired_ids), str(independent_id))
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "One shared instance by choice is different from one reachable only through global state.")


if __name__ == "__main__":
    main()