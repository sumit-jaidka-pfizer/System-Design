from rich.console import Console
from rich.table import Table


def lookup(order_id: int, runs: list[dict[int, int]]) -> tuple[int | None, int]:
    for consulted, run in enumerate(reversed(runs), start=1):
        if order_id in run:
            return run[order_id], consulted
    return None, len(runs)


def main() -> None:
    page_bytes = 4_096
    record_bytes = 16
    records_per_page = page_bytes // record_bytes
    batches = (
        ((1, 1), (2, 2), (1, 3), (300, 1)),
        ((1, 4), (3, 1), (300, 2), (300, 3)),
        ((2, 5), (300, 4), (3, 2), (301, 1)),
    )

    pages_written = 0
    page_values: dict[int, int] = {}
    sorted_runs: list[dict[int, int]] = []
    for batch in batches:
        pending = dict(batch)
        pages_written += len({(order_id - 1) // records_per_page for order_id in pending})
        page_values.update(pending)
        sorted_runs.append(dict(sorted(pending.items())))

    merged = dict(sorted({order_id: quantity for run in sorted_runs for order_id, quantity in run.items()}.items()))
    if merged != page_values:
        raise RuntimeError("Both strategies must preserve the same final values")

    page_total = pages_written * page_bytes
    flush_total = sum(len(run) for run in sorted_runs) * record_bytes
    merge_total = len(merged) * record_bytes

    writes = Table(title="Modeled data bytes for three batches of the same changes")
    writes.add_column("Strategy")
    writes.add_column("Batch writes", justify="right")
    writes.add_column("Merge writes", justify="right")
    writes.add_column("Total bytes", justify="right")
    writes.add_row("Rewrite touched pages", f"{page_total:,}", "0", f"{page_total:,}")
    writes.add_row("Append sorted runs then merge", str(flush_total), str(merge_total), str(flush_total + merge_total))

    reads = Table(title="Run probes while reading the same logical data")
    reads.add_column("Order ID")
    reads.add_column("Result")
    reads.add_column("Before merge", justify="right")
    reads.add_column("After merge", justify="right")
    for order_id in (1, 999):
        first_value, before = lookup(order_id, sorted_runs)
        last_value, after = lookup(order_id, [merged])
        if first_value != last_value:
            raise RuntimeError("The merge changed the result of a lookup")
        reads.add_row(str(order_id), "Missing" if first_value is None else str(first_value), str(before), str(after))

    console = Console()
    console.print(writes)
    console.print(reads)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] Appending postpones some work. Merging writes "
        "records again but leaves fewer runs to consult. These are modeled costs, not disk timings."
    )


if __name__ == "__main__":
    main()