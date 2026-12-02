import asyncio
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from time import perf_counter

import httpx
import uvicorn
from rich.console import Console
from rich.table import Table

from orders_api import create_app


@asynccontextmanager
async def local_orders() -> AsyncIterator[httpx.AsyncClient]:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        config = uvicorn.Config(create_app(), log_level="warning", access_log=False, lifespan="off")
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


async def main() -> None:
    order_count = 50
    payload = {"item": "notebook", "quantity": 1}
    latencies_ms: list[float] = []
    unexpected = 0

    async with local_orders() as client:
        run_started = perf_counter()
        for order_id in range(1, order_count + 1):
            expected_order = {"id": order_id, **payload}
            for method, path, expected_status, body in (
                ("POST", "/orders", 201, payload),
                ("GET", f"/orders/{order_id}", 200, None),
            ):
                request_started = perf_counter()
                response = await client.request(method, path, json=body)
                latencies_ms.append((perf_counter() - request_started) * 1_000)
                try:
                    response_matches = (
                        response.status_code == expected_status and response.json() == expected_order
                    )
                except ValueError:
                    response_matches = False
                if not response_matches:
                    unexpected += 1
        elapsed_seconds = perf_counter() - run_started
        original_status = (await client.get(f"/orders/{order_count}")).status_code

    async with local_orders() as restarted_client:
        fresh_status = (await restarted_client.get(f"/orders/{order_count}")).status_code

    table = Table(title=f"Loopback HTTP: {order_count} create/read pairs, one request in flight")
    table.add_column("Metric")
    table.add_column("Observed", justify="right")
    request_count = len(latencies_ms)
    table.add_row("Completed requests", str(request_count))
    table.add_row("Completions per second", f"{request_count / elapsed_seconds:.1f}")
    table.add_row("Unexpected status or body", str(unexpected))
    ordered_latencies = sorted(latencies_ms)
    for percentile in (50, 99):
        rank = (percentile * request_count + 99) // 100
        table.add_row(f"p{percentile} request latency", f"{ordered_latencies[rank - 1]:.3f} ms")

    restart_table = Table(title="Repeat the last lookup after starting a fresh service instance")
    restart_table.add_column("Request")
    restart_table.add_column("Before stop", justify="right")
    restart_table.add_column("Fresh app", justify="right")
    restart_table.add_row(f"GET /orders/{order_count}", str(original_status), str(fresh_status))

    console = Console()
    console.print(table)
    console.print(restart_table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] The HTTP service can return an order "
        "while its dictionary exists. Starting the same app fresh does not recover the record. "
        "This single-client baseline is not a capacity limit."
    )

    if unexpected or (original_status, fresh_status) != (200, 404):
        raise RuntimeError("The baseline or fresh-instance check did not match the orders contract")


if __name__ == "__main__":
    asyncio.run(main())