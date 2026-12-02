from collections.abc import Iterable

from rich.console import Console
from rich.table import Table


def count_line_fills(indices: Iterable[int], values_per_line: int) -> int:
    resident_line: int | None = None
    fills = 0
    for index in indices:
        line = index // values_per_line
        if line != resident_line:
            fills += 1
            resident_line = line
    return fills


def main() -> None:
    values_per_line = 64 // 8
    value_count = 64
    adjacent = range(value_count)
    interleaved = [
        line_start + offset
        for offset in range(values_per_line)
        for line_start in range(0, value_count, values_per_line)
    ]

    adjacent_fills = count_line_fills(adjacent, values_per_line)
    interleaved_fills = count_line_fills(interleaved, values_per_line)

    table = Table(title="Cache model: room for one 64-byte line")
    table.add_column("Access pattern")
    table.add_column("8-byte values read", justify="right")
    table.add_column("Simulated line fills", justify="right")
    table.add_row("Adjacent values", str(value_count), str(adjacent_fills))
    table.add_row("Interleave all eight lines", str(value_count), str(interleaved_fills))

    console = Console()
    console.print(table)
    console.print(
        f"[bold yellow]Key Architect Insight:[/bold yellow] Interleaving needed "
        f"{interleaved_fills / adjacent_fills:g}x as many fills in this one-line model. "
        "The values did not change; the order changed how long each line could be reused."
    )


if __name__ == "__main__":
    main()