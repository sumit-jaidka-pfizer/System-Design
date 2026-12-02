from rich.console import Console
from rich.table import Table


def scan(order_ids: list[int], target_id: int) -> tuple[bool, int]:
    for probes, order_id in enumerate(order_ids, start=1):
        if order_id == target_id:
            return True, probes
    return False, len(order_ids)


def binary_search(order_ids: list[int], target_id: int) -> tuple[bool, int]:
    first = 0
    last = len(order_ids) - 1
    probes = 0
    while first <= last:
        middle = (first + last) // 2
        candidate = order_ids[middle]
        probes += 1
        if candidate == target_id:
            return True, probes
        if candidate < target_id:
            first = middle + 1
        else:
            last = middle - 1
    return False, probes


def main() -> None:
    table = Table(title="Items inspected to find the last order ID")
    table.add_column("Order IDs", justify="right")
    table.add_column("Scan probes", justify="right")
    table.add_column("Binary search probes", justify="right")
    table.add_column("Scan / binary", justify="right")

    for count in (8, 1024):
        order_ids = list(range(1, count + 1))
        scan_found, scan_probes = scan(order_ids, count)
        binary_found, binary_probes = binary_search(order_ids, count)
        if not (scan_found and binary_found):
            raise RuntimeError(f"Could not find order {count}")
        table.add_row(f"{count:,}", str(scan_probes), str(binary_probes), f"{scan_probes / binary_probes:.1f}x")

    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] Binary search can discard roughly "
        "half the remaining IDs per probe because the list is sorted. This counts items, not time."
    )


if __name__ == "__main__":
    main()