import asyncio
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import httpx
from fastapi import FastAPI
from rich.console import Console
from rich.table import Table


def create_origin(path: Path) -> FastAPI:
    level_two_labs = Path(__file__).resolve().parents[2] / "02-Storage-Engines-And-Databases" / "labs"
    sys.path.insert(0, str(level_two_labs))
    try:
        return import_module("orders_sqlite").create_app(path)
    finally:
        sys.path.pop(0)


@dataclass
class ReadPath:
    origin: httpx.AsyncClient
    cache: dict[int, httpx.Response] | None = None
    origin_reads: int = 0

    async def get_order(self, order_id: int) -> httpx.Response:
        if self.cache is not None and order_id in self.cache:
            return self.cache[order_id]

        self.origin_reads += 1
        response = await self.origin.get(f"/orders/{order_id}")
        if self.cache is not None and response.status_code == 200:
            self.cache[order_id] = response
        return response


async def measure(reads: ReadPath, order_ids: tuple[int, ...]) -> tuple[list[tuple[int, object]], float]:
    responses: list[tuple[int, object]] = []
    started = perf_counter()
    for order_id in order_ids:
        response = await reads.get_order(order_id)
        responses.append((response.status_code, response.json()))
    return responses, (perf_counter() - started) * 1000


async def main() -> None:
    order_ids = ((1,) * 20 + (2,) * 4 + (99,)) * 4
    expected_by_id = {
        1: (200, {"id": 1, "item": "notebook", "quantity": 1}),
        2: (200, {"id": 2, "item": "pen", "quantity": 1}),
        99: (404, {"detail": "Order not found"}),
    }
    expected = [expected_by_id[order_id] for order_id in order_ids]

    with TemporaryDirectory(prefix="orders-cache-lab-") as temporary:
        database_path = Path(temporary) / "orders.db"
        transport = httpx.ASGITransport(app=create_origin(database_path))
        async with httpx.AsyncClient(transport=transport, base_url="http://orders.test") as origin:
            for item in ("notebook", "pen"):
                created = await origin.post("/orders", json={"item": item, "quantity": 1})
                if created.status_code != 201:
                    raise RuntimeError("The original orders API could not seed the workload")

            baseline = ReadPath(origin)
            saved_replies: dict[int, httpx.Response] = {}
            cached = ReadPath(origin, cache=saved_replies)
            baseline_replies, baseline_ms = await measure(baseline, order_ids)
            cached_replies, cached_ms = await measure(cached, order_ids)
            if baseline_replies != expected or cached_replies != expected:
                raise RuntimeError("The two paths must preserve the order replies")
            baseline_reads, cached_reads = baseline.origin_reads, cached.origin_reads
            if (baseline_reads, cached_reads) != (100, 6):
                raise RuntimeError("Expected 100 origin reads without caching and 6 with it")

            with closing(sqlite3.connect(database_path, autocommit=True)) as database:
                database.execute("UPDATE orders SET quantity = ? WHERE id = ?", (3, 1))
            stale = (await cached.get_order(1)).json()["quantity"]
            current = (await origin.get("/orders/1")).json()["quantity"]
            if (stale, current, cached.origin_reads) != (1, 3, cached_reads):
                raise RuntimeError("Expected a stale hit without a new origin read")
            del saved_replies[1]
            refetched = (await cached.get_order(1)).json()["quantity"]
            if (refetched, cached.origin_reads) != (3, cached_reads + 1):
                raise RuntimeError("The next read should fetch the corrected quantity after removal")

    table = Table(title="Same 100 reads against the Level 2 SQLite orders app")
    table.add_column("Path")
    table.add_column("Origin GETs", justify="right")
    table.add_column("Total replies", justify="right")
    table.add_column("One run (ms)", justify="right")
    table.add_row("Unchanged", str(baseline_reads), str(len(baseline_replies)), f"{baseline_ms:.1f}")
    table.add_row("Cache successful reads", str(cached_reads), str(len(cached_replies)), f"{cached_ms:.1f}")

    freshness = Table(title="Quantity after the SQLite correction (outside the timed workload)")
    freshness.add_column("Read path")
    freshness.add_column("Quantity", justify="right")
    freshness.add_row("Cache before removing the old copy", str(stale))
    freshness.add_row("Direct origin read", str(current))
    freshness.add_row("Cache after removing the old copy", str(refetched))

    console = Console()
    console.print(table)
    console.print(freshness)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] Repeated reads can skip origin calls, "
        "but an old answer can survive a source update. The timings are an in-process observation, not capacity."
    )


if __name__ == "__main__":
    asyncio.run(main())