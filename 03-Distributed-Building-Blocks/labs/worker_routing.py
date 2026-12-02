from math import lcm

from rich.console import Console
from rich.table import Table


def count_moved_slots(old_workers: int, new_workers: int) -> tuple[int, int]:
    slots = lcm(old_workers, new_workers)
    moved = sum(
        slot % old_workers != slot % new_workers
        for slot in range(slots)
    )
    return moved, slots


def main() -> None:
    table = Table(title="Same hash values, different worker counts")
    table.add_column("Change")
    table.add_column("Slots checked", justify="right")
    table.add_column("Slots that move", justify="right")
    table.add_column("Share moved", justify="right")

    for old_workers, new_workers in ((2, 3), (4, 5)):
        moved, slots = count_moved_slots(old_workers, new_workers)
        if (moved, slots) != (old_workers * old_workers, old_workers * new_workers):
            raise RuntimeError("The count did not match the uniform-slot model")
        table.add_row(f"{old_workers} to {new_workers}", str(slots), str(moved), f"{moved / slots:.1%}")

    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] An unchanged key can move because the "
        "divisor changed. These are counts of equally likely slots, not a network or timing test."
    )


if __name__ == "__main__":
    main()