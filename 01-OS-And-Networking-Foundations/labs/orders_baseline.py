import argparse
import asyncio
import socket
import sys
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import httpx
import uvicorn
from fastapi import FastAPI
from rich.console import Console
from rich.table import Table

from orders_api import create_app

ORDER_COUNT = 50
ORDER_INPUT: dict[str, str | int] = {"item": "notebook", "quantity": 1}


@dataclass(frozen=True)
class RunResult:
    request_count: int
    unexpected_replies: int
    completions_per_second: float
    p50_ms: float
    p99_ms: float
    original_status: int
    fresh_status: int


@asynccontextmanager
async def local_orders(app: FastAPI) -> AsyncGenerator[httpx.AsyncClient, None]:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        config = uvicorn.Config(app, log_level="warning", access_log=False, lifespan="off")
        server = uvicorn.Server(config)
        serving = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    if serving.done():
                        serving.result()
                        raise RuntimeError("The local orders server stopped before becoming ready")
                    await asyncio.sleep(0.01)

            async with httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{port}", timeout=5.0, trust_env=False
            ) as client:
                yield client
        finally:
            server.should_exit = True
            await asyncio.wait_for(serving, timeout=5)


def load_sqlite_app(path: Path) -> FastAPI:
    labs = Path(__file__).resolve().parents[2] / "02-Storage-Engines-And-Databases" / "labs"
    sys.path.insert(0, str(labs))
    try:
        app: object = import_module("orders_sqlite").create_app(path)
    finally:
        sys.path.pop(0)
    if not isinstance(app, FastAPI):
        raise TypeError("The SQLite orders factory did not return a FastAPI app")
    return app


def matches_order(response: httpx.Response, status: int, order: dict[str, str | int]) -> bool:
    if response.status_code != status:
        return False
    try:
        return response.json() == order
    except ValueError:
        return False


async def run_backend(name: str, factory: Callable[[], FastAPI], *, persistent: bool = False) -> RunResult:
    latencies_ms: list[float] = []
    unexpected = 0
    last_path = f"/orders/{ORDER_COUNT}"
    last_order = {"id": ORDER_COUNT, **ORDER_INPUT}
    retry_headers = {"Idempotency-Key": "loopback-pencil"}
    retry_input: dict[str, str | int] = {"item": "pencil", "quantity": 2}
    retry_order = {"id": ORDER_COUNT + 1, **retry_input}

    async with local_orders(factory()) as client:
        run_started = perf_counter()
        for order_id in range(1, ORDER_COUNT + 1):
            expected_order = {"id": order_id, **ORDER_INPUT}
            for method, path, expected_status, body in (
                ("POST", "/orders", 201, ORDER_INPUT),
                ("GET", f"/orders/{order_id}", 200, None),
            ):
                request_started = perf_counter()
                response = await client.request(method, path, json=body)
                latencies_ms.append((perf_counter() - request_started) * 1_000)
                if not matches_order(response, expected_status, expected_order):
                    unexpected += 1
        elapsed_seconds = perf_counter() - run_started
        if unexpected:
            raise RuntimeError(
                f"{name}: {unexpected} of {len(latencies_ms)} timed replies had an unexpected status or body"
            )
        original = await client.get(last_path)
        if not matches_order(original, 200, last_order):
            raise RuntimeError(f"{name}: {last_path} did not return the last order before shutdown")
        if persistent:
            created = await client.post("/orders", json=retry_input, headers=retry_headers)
            if not matches_order(created, 201, retry_order):
                raise RuntimeError(f"{name}: could not create the order for the retry check")

    async with local_orders(factory()) as client:
        fresh = await client.get(last_path)
        if persistent:
            if not matches_order(fresh, 200, last_order):
                raise RuntimeError(f"{name}: {last_path} did not return the same order after reopening")
            replay = await client.post("/orders", json=retry_input, headers=retry_headers)
            if not matches_order(replay, 201, retry_order):
                raise RuntimeError(f"{name}: same-key retry after reopening did not return the original order")
            conflict = await client.post("/orders", json={**retry_input, "quantity": 3}, headers=retry_headers)
            if conflict.status_code != 409:
                raise RuntimeError(f"{name}: changed input with the same key returned {conflict.status_code}, expected 409")
        elif fresh.status_code != 404:
            raise RuntimeError(f"{name}: {last_path} returned {fresh.status_code} in a fresh app, expected 404")

    count = len(latencies_ms)
    ordered = sorted(latencies_ms)
    return RunResult(
        request_count=count,
        unexpected_replies=unexpected,
        completions_per_second=count / elapsed_seconds,
        p50_ms=ordered[(50 * count + 99) // 100 - 1],
        p99_ms=ordered[(99 * count + 99) // 100 - 1],
        original_status=original.status_code,
        fresh_status=fresh.status_code,
    )


def print_results(runs: dict[str, RunResult]) -> None:
    table = Table(title=f"Loopback HTTP: {ORDER_COUNT} create/read pairs, one request in flight")
    table.add_column("Metric")
    for name in runs:
        table.add_column(name, justify="right")
    table.add_row("Completed requests", *(str(run.request_count) for run in runs.values()))
    table.add_row("Completions per second", *(f"{run.completions_per_second:.1f}" for run in runs.values()))
    table.add_row("Unexpected status or body", *(str(run.unexpected_replies) for run in runs.values()))
    table.add_row("p50 request latency", *(f"{run.p50_ms:.3f} ms" for run in runs.values()))
    table.add_row("p99 request latency", *(f"{run.p99_ms:.3f} ms" for run in runs.values()))

    restart_table = Table(title=f"Untimed GET /orders/{ORDER_COUNT}: original and fresh app")
    restart_table.add_column("Backend")
    restart_table.add_column("Before stop", justify="right")
    restart_table.add_column("Fresh app", justify="right")
    for name, run in runs.items():
        restart_table.add_row(name, str(run.original_status), str(run.fresh_status))

    console = Console()
    console.print(table)
    console.print(restart_table)
    if "SQLite" in runs:
        console.print(f"SQLite same-key retry after reopening: 201, original order {ORDER_COUNT + 1}; changed input: 409.")
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] Timing a successful reply does not test "
        "whether a new app can recover the order. This single-client baseline is not a capacity limit."
    )


async def main(*, compare_sqlite: bool = False) -> None:
    runs = {"In memory": await run_backend("In memory", create_app)}
    if compare_sqlite:
        with TemporaryDirectory(prefix="orders-loopback-") as temporary:
            path = Path(temporary) / "orders.db"
            runs["SQLite"] = await run_backend("SQLite", lambda: load_sqlite_app(path), persistent=True)
    print_results(runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Time the orders API over loopback and verify a fresh instance.")
    parser.add_argument("--compare-sqlite", action="store_true", help="Repeat the same workload with the Level 2 SQLite app.")
    asyncio.run(main(compare_sqlite=parser.parse_args().compare_sqlite))