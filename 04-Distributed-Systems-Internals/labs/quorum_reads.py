from dataclasses import dataclass
from itertools import combinations

from rich.console import Console
from rich.table import Table


@dataclass(frozen=True)
class Version:
    number: int
    quantity: int


def minimum_overlap(nodes: str, read_size: int, write_size: int) -> int:
    return min(
        len(set(readers).intersection(writers))
        for readers in combinations(nodes, read_size)
        for writers in combinations(nodes, write_size)
    )


def read_highest(replicas: dict[str, Version], readers: str) -> Version:
    return max((replicas[node] for node in readers), key=lambda version: version.number)


def main() -> None:
    nodes = "ABCDE"
    overlaps = Table(title="Smallest read/write overlap across five fixed replicas")
    overlaps.add_column("Read size")
    overlaps.add_column("Write size")
    overlaps.add_column("Shared replicas", justify="right")
    for read_size, write_size, expected in ((2, 3, 0), (2, 4, 1), (3, 3, 1)):
        overlap = minimum_overlap(nodes, read_size, write_size)
        if overlap != expected:
            raise RuntimeError("Wrong minimum overlap")
        overlaps.add_row(str(read_size), str(write_size), str(overlap))

    original = Version(number=1, quantity=1)
    update = Version(number=2, quantity=2)
    replicas = dict.fromkeys(nodes, original)
    replicas["A"] = update
    first = read_highest(replicas, "ABC")
    later = read_highest(replicas, "CDE")
    for node in "BC":
        replicas[node] = update
    complete = read_highest(replicas, "CDE")
    if (first, later, complete) != (update, original, update):
        raise RuntimeError("The read trace did not expose the expected visibility gap")

    reads = Table(title="Read the highest version seen, without writing it back")
    reads.add_column("When")
    reads.add_column("Read group")
    reads.add_column("Version", justify="right")
    reads.add_column("Quantity", justify="right")
    for label, readers, seen in (
        ("Pending write on A: first read", "A, B, C", first),
        ("Same pending write: later read", "C, D, E", later),
        ("Write reaches A, B, C: next read", "C, D, E", complete),
    ):
        reads.add_row(label, readers, str(seen.number), str(seen.quantity))

    console = Console()
    console.print(overlaps)
    console.print(reads)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] A planned majority write and a majority read "
        "must overlap. The pending write was not on a majority, so the two reads can go backward."
    )


if __name__ == "__main__":
    main()