import hashlib
from collections.abc import Callable, Iterable

from rich.console import Console
from rich.table import Table

SHARDS = 4
IDS_PER_RANGE = 16


def range_shard(order_id: int) -> int:
    return (order_id - 1) // IDS_PER_RANGE


def hash_shard(order_id: int) -> int:
    hashed = hashlib.sha256(str(order_id).encode("ascii")).digest()
    return int.from_bytes(hashed[:8], "big") % SHARDS


def count_requests(order_ids: Iterable[int], route: Callable[[int], int]) -> list[int]:
    counts = [0] * SHARDS
    for order_id in order_ids:
        counts[route(order_id)] += 1
    return counts


def main() -> None:
    workloads = (
        ("One request per ID (1-64)", tuple(range(1, 65))),
        ("Recent IDs (49-64)", tuple(range(49, 65)) * 6),
        ("One popular order (64)", (64,) * 96),
    )
    table = Table(title="Requests routed to four simulated order shards")
    table.add_column("Workload")
    table.add_column("Placement")
    for shard in range(SHARDS):
        table.add_column(f"Shard {shard}", justify="right")

    for label, order_ids in workloads:
        for placement, route in (("Range", range_shard), ("Hash", hash_shard)):
            counts = count_requests(order_ids, route)
            if sum(counts) != len(order_ids):
                raise RuntimeError("Not every request was counted")
            table.add_row(label, placement, *(str(count) for count in counts))

    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] Hashing can spread nearby order IDs, but "
        "repeated requests for one ID still route to one shard. Count requests, not just stored rows."
    )


if __name__ == "__main__":
    main()