import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter, sleep

from rich.console import Console
from rich.table import Table


def blocking_order(order_id: int, wait_seconds: float) -> int:
    sleep(wait_seconds)
    return order_id


def threaded_orders(order_ids: list[int], wait_seconds: float, limit: int) -> list[int]:
    with ThreadPoolExecutor(max_workers=limit) as workers:
        return list(workers.map(lambda order_id: blocking_order(order_id, wait_seconds), order_ids))


async def async_orders(order_ids: list[int], wait_seconds: float, limit: int) -> list[int]:
    slots = asyncio.Semaphore(limit)

    async def handle_order(order_id: int) -> int:
        async with slots:
            await asyncio.sleep(wait_seconds)
            return order_id

    return await asyncio.gather(*(handle_order(order_id) for order_id in order_ids))


def main() -> None:
    order_ids = list(range(1, 9))
    wait_seconds = 0.05
    limit = 4
    approaches: tuple[tuple[str, int, Callable[[], list[int]]], ...] = (
        ("Serial blocking", 1, lambda: [blocking_order(order_id, wait_seconds) for order_id in order_ids]),
        ("Blocking in a thread pool", limit, lambda: threaded_orders(order_ids, wait_seconds, limit)),
        ("Cooperative async tasks", limit, lambda: asyncio.run(async_orders(order_ids, wait_seconds, limit))),
    )

    table = Table(title="Eight orders, with a simulated 50 ms wait per order")
    table.add_column("Execution strategy")
    table.add_column("In-flight limit", justify="right")
    table.add_column("Completed", justify="right")
    table.add_column("Wall time (ms)", justify="right")
    table.add_column("Serial / elapsed", justify="right")

    serial_ms: float | None = None
    for label, in_flight, run_orders in approaches:
        started = perf_counter()
        completed = run_orders()
        elapsed_ms = (perf_counter() - started) * 1_000
        if completed != order_ids:
            raise RuntimeError(f"{label} did not finish the same orders")
        if serial_ms is None:
            serial_ms = elapsed_ms
        table.add_row(label, str(in_flight), str(len(completed)), f"{elapsed_ms:.1f}", f"{serial_ms / elapsed_ms:.2f}x")

    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] Both concurrent approaches overlap waits. "
        "The sleeping work did not become faster, and this lab does not compare CPU-bound work."
    )


if __name__ == "__main__":
    main()