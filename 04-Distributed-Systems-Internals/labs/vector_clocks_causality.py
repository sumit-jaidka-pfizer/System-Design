from dataclasses import dataclass

from rich.console import Console
from rich.table import Table


@dataclass(frozen=True)
class Stamp:
    lamport: int
    vector: tuple[int, ...]


class Clock:
    def __init__(self, process_index: int, process_count: int) -> None:
        self.process_index = process_index
        self.lamport = 0
        self.vector = [0] * process_count

    def record(self, received: Stamp | None = None) -> Stamp:
        if received is not None:
            self.lamport = max(self.lamport, received.lamport)
            self.vector = [
                max(local, remote)
                for local, remote in zip(self.vector, received.vector, strict=True)
            ]
        self.lamport += 1
        self.vector[self.process_index] += 1
        return Stamp(self.lamport, tuple(self.vector))


def compare_vectors(left: Stamp, right: Stamp) -> str:
    if left.vector == right.vector:
        return "Same vector"
    pairs = tuple(zip(left.vector, right.vector, strict=True))
    if all(first <= second for first, second in pairs):
        return "Before"
    if all(first >= second for first, second in pairs):
        return "After"
    return "Concurrent"


def main() -> None:
    orders = Clock(process_index=0, process_count=2)
    stockroom = Clock(process_index=1, process_count=2)
    sent = orders.record()
    counted = stockroom.record()
    followup = orders.record()
    received = stockroom.record(sent)
    if (sent, counted, followup, received) != (
        Stamp(1, (1, 0)), Stamp(1, (0, 1)), Stamp(2, (2, 0)), Stamp(2, (1, 2))
    ):
        raise RuntimeError("The clock stamps did not match the message trace")

    table = Table(title="Two clocks disagree about a message's journey")
    table.add_column("Event")
    table.add_column("Local wall ms", justify="right")
    table.add_column("Lamport", justify="right")
    table.add_column("Vector (orders, stockroom)")
    for event, wall_ms, stamp in (
        ("Orders sends request", 120, sent),
        ("Stockroom counts items locally", 70, counted),
        ("Orders handles another input locally", 125, followup),
        ("Stockroom receives request", 90, received),
    ):
        table.add_row(event, str(wall_ms), str(stamp.lamport), str(stamp.vector))

    relations = Table(title="Compare the first event with the second")
    relations.add_column("Pair")
    relations.add_column("Vector relation")
    for label, first, second, expected in (
        ("Send vs. receive", sent, received, "Before"),
        ("Stockroom count vs. orders' local follow-up", counted, followup, "Concurrent"),
    ):
        relation = compare_vectors(first, second)
        if relation != expected:
            raise RuntimeError(f"Unexpected causal relation for {label}")
        relations.add_row(label, relation)

    console = Console()
    console.print(table)
    console.print(relations)
    console.print(
        f"Modeled wall-clock step: elapsed by wall time {1000 - 1200} ms; "
        f"elapsed by monotonic time {5150 - 5000} ms."
    )
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] Wall readings can disagree. A message "
        "makes send precede receive, but a smaller Lamport number alone does not prove a dependency."
    )


if __name__ == "__main__":
    main()