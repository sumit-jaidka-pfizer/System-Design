import asyncio
from contextlib import AsyncExitStack
from dataclasses import dataclass
from random import Random
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Response
from rich.console import Console
from rich.table import Table

Policy = Literal["Round robin", "Power of two choices"]


@dataclass
class Worker:
    name: str
    client: httpx.AsyncClient
    healthy: bool = False
    in_flight: int = 0

    async def probe(self) -> None:
        try:
            self.healthy = (await self.client.get("/health")).status_code == 200
        except httpx.RequestError:
            self.healthy = False

    async def fetch_order(self, order_id: int) -> httpx.Response:
        self.in_flight += 1
        try:
            return await self.client.get(f"/orders/{order_id}")
        finally:
            self.in_flight -= 1


class Router:
    def __init__(self, workers: list[Worker]) -> None:
        self.workers = workers
        self.next_index = 0
        self.random = Random(42)

    def choose(self, policy: Policy) -> Worker | None:
        healthy = [worker for worker in self.workers if worker.healthy]
        if not healthy:
            return None
        if policy == "Round robin":
            worker = healthy[self.next_index % len(healthy)]
            self.next_index += 1
            return worker
        candidates = self.random.sample(healthy, k=min(2, len(healthy)))
        return min(candidates, key=lambda worker: worker.in_flight)


def create_proxy(router: Router, policy: Policy) -> FastAPI:
    proxy = FastAPI()

    @proxy.get("/orders/{order_id}")
    async def get_order(order_id: int) -> Response:
        worker = router.choose(policy)
        if worker is None:
            raise HTTPException(503, "No healthy worker")
        try:
            reply = await worker.fetch_order(order_id)
        except httpx.TimeoutException as error:
            raise HTTPException(504, "Worker request timed out") from error
        except httpx.RequestError as error:
            raise HTTPException(502, "Worker request failed") from error
        return Response(
            content=reply.content,
            status_code=reply.status_code,
            media_type=reply.headers.get("content-type"),
            headers={"X-Lab-Worker": worker.name},
        )

    return proxy


def test_transport(
    available: bool,
    held_request: tuple[asyncio.Event, asyncio.Event] | None = None,
    *,
    read_failure: type[httpx.RequestError] | None = None,
) -> httpx.MockTransport:
    async def reply(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200 if available else 503)
        if not available:
            return httpx.Response(503)
        if read_failure is not None:
            raise read_failure("Simulated worker failure", request=request)
        if request.url.path == "/orders/41" and held_request is not None:
            started, release = held_request
            started.set()
            await release.wait()
            return httpx.Response(200, json={"id": 41, "item": "pen", "quantity": 1})
        if request.url.path == "/orders/42":
            return httpx.Response(200, json={"id": 42, "item": "notebook", "quantity": 1})
        return httpx.Response(404)

    return httpx.MockTransport(reply)


async def through_proxy(router: Router, policy: Policy, order_id: int) -> httpx.Response:
    transport = httpx.ASGITransport(app=create_proxy(router, policy))
    async with httpx.AsyncClient(transport=transport, base_url="http://proxy.test") as client:
        return await client.get(f"/orders/{order_id}")


async def main() -> None:
    started, release = asyncio.Event(), asyncio.Event()
    table = Table(title="Choose an orders worker, then handle its result")
    table.add_column("Case")
    table.add_column("Worker chosen")
    table.add_column("HTTP status", justify="right")

    async with AsyncExitStack() as stack:
        workers = [
            Worker(
                name,
                await stack.enter_async_context(
                    httpx.AsyncClient(transport=transport, base_url=f"http://{name}.test")
                ),
            )
            for name, transport in (
                ("busy", test_transport(True, (started, release))),
                ("idle", test_transport(True)),
                ("unhealthy", test_transport(False)),
            )
        ]
        await asyncio.gather(*(worker.probe() for worker in workers))
        if [worker.healthy for worker in workers] != [True, True, False]:
            raise RuntimeError("The health probes did not find the expected workers")

        held = asyncio.create_task(workers[0].fetch_order(41))
        try:
            await asyncio.wait_for(started.wait(), timeout=5)
            cases: tuple[tuple[Policy, str], ...] = (
                ("Round robin", "busy"),
                ("Power of two choices", "idle"),
            )
            for policy, expected in cases:
                reply = await through_proxy(Router(workers), policy, 42)
                if (reply.status_code, reply.headers.get("X-Lab-Worker"), reply.json()) != (
                    200, expected, {"id": 42, "item": "notebook", "quantity": 1}
                ):
                    raise RuntimeError(f"Unexpected reply for {policy}")
                table.add_row(policy, expected, str(reply.status_code))
        finally:
            release.set()
            await held

        reply = await through_proxy(Router([workers[2]]), "Round robin", 42)
        if reply.status_code != 503 or any(worker.in_flight for worker in workers):
            raise RuntimeError("Expected no route and no remaining in-flight requests")
        table.add_row("No healthy workers", "None", str(reply.status_code))

        for label, failure, expected_status in (
            ("Could not connect after probe", httpx.ConnectError, 502),
            ("Timed out after probe", httpx.ReadTimeout, 504),
        ):
            transport = test_transport(True, read_failure=failure)
            async with httpx.AsyncClient(transport=transport, base_url="http://probe-ok.test") as client:
                worker = Worker("probe-ok", client)
                await worker.probe()
                if not worker.healthy:
                    raise RuntimeError("The worker must pass its probe before the order request fails")
                reply = await through_proxy(Router([worker]), "Round robin", 42)
                if (reply.status_code, worker.in_flight) != (expected_status, 0):
                    raise RuntimeError(f"Unexpected status or in-flight count for {label}")
                table.add_row(label, worker.name, str(reply.status_code))

    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] Health decides who is eligible. "
        "In-flight work can help pick among eligible workers. These are routing results, not timings."
    )


if __name__ == "__main__":
    asyncio.run(main())