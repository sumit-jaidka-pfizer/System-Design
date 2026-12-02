import argparse
import asyncio
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

import httpx
import uvicorn
from fastapi import FastAPI, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from rich.console import Console
from rich.table import Table

from orders_tables import create_item_index, create_orders_table, lookup_item

SQLITE_INT_MAX = (1 << 63) - 1


class OrderInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    item: str = Field(min_length=1, max_length=80, pattern=r"^[^\x00]+$")
    quantity: int = Field(strict=True, gt=0, le=SQLITE_INT_MAX)


class Order(OrderInput):
    id: int


@contextmanager
def open_database(path: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(path, autocommit=True, timeout=5)) as database:
        database.execute("PRAGMA foreign_keys = ON")
        yield database


def create_app(path: Path) -> FastAPI:
    with open_database(path) as database:
        mode = database.execute("PRAGMA journal_mode = WAL").fetchone()[0]
        if mode != "wal":
            raise RuntimeError(f"Expected a file-backed WAL database, got {mode!r}")
        create_orders_table(database)
        database.execute(
            """
            CREATE TABLE IF NOT EXISTS order_requests (
                request_key TEXT PRIMARY KEY,
                order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id)
            ) STRICT
            """
        )

    service = FastAPI(title="Level 2 Orders")

    @service.post("/orders", status_code=status.HTTP_201_CREATED)
    def create_order(
        order_input: OrderInput,
        request_key: Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=128)] = None,
    ) -> Order:
        requested = (order_input.item, order_input.quantity)
        with open_database(path) as database:
            database.execute("BEGIN IMMEDIATE")
            try:
                saved = None
                if request_key is not None:
                    saved = database.execute(
                        """
                        SELECT orders.id, orders.item, orders.quantity
                        FROM order_requests JOIN orders ON orders.id = order_requests.order_id
                        WHERE order_requests.request_key = ?
                        """,
                        (request_key,),
                    ).fetchone()

                if saved is not None:
                    order_id, item, quantity = saved
                    if (item, quantity) != requested:
                        raise HTTPException(status.HTTP_409_CONFLICT, "Request key already used for a different order")
                else:
                    cursor = database.execute("INSERT INTO orders (item, quantity) VALUES (?, ?)", requested)
                    order_id = cursor.lastrowid
                    if order_id is None:
                        raise RuntimeError("The insert did not return an order ID")
                    if request_key is not None:
                        database.execute(
                            "INSERT INTO order_requests (request_key, order_id) VALUES (?, ?)",
                            (request_key, order_id),
                        )
                database.execute("COMMIT")
            except Exception:
                if database.in_transaction:
                    database.execute("ROLLBACK")
                raise

        return Order(id=order_id, item=order_input.item, quantity=order_input.quantity)

    @service.get("/orders/{order_id}")
    def get_order(order_id: int) -> Order:
        if not 1 <= order_id <= SQLITE_INT_MAX:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
        with open_database(path) as database:
            saved = database.execute("SELECT id, item, quantity FROM orders WHERE id = ?", (order_id,)).fetchone()
        if saved is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
        return Order(id=saved[0], item=saved[1], quantity=saved[2])

    return service


def expect_status(response: httpx.Response, expected: int) -> None:
    if response.status_code != expected:
        raise RuntimeError(f"Expected HTTP {expected}, got {response.status_code}")


def expect_order(response: httpx.Response, expected: int) -> Order:
    expect_status(response, expected)
    return Order.model_validate(response.json())


def local_client(path: Path) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(path)), base_url="http://orders.test")


async def exercise() -> None:
    pairs = 50
    keyed_input = {"item": "pencil", "quantity": 2}
    retry_key = {"Idempotency-Key": "checkout-51"}

    with TemporaryDirectory(prefix="orders-capstone-") as temporary:
        path = Path(temporary) / "orders.db"
        async with local_client(path) as client:
            for order_id in range(1, pairs + 1):
                expected = Order(id=order_id, item="notebook", quantity=1)
                created = expect_order(await client.post("/orders", json={"item": "notebook", "quantity": 1}), 201)
                fetched = expect_order(await client.get(f"/orders/{created.id}"), 200)
                if created != expected or fetched != expected:
                    raise RuntimeError("A create/read pair did not match the Level 1 contract")

            expect_status(await client.get("/orders/999"), 404)
            expect_status(await client.post("/orders", json={"item": "notebook", "quantity": 0}), 422)
            expect_status(await client.get(f"/orders/{SQLITE_INT_MAX + 1}"), 404)
            for invalid_input in (
                {"item": "notebook", "quantity": SQLITE_INT_MAX + 1},
                {"item": "\x00notebook", "quantity": 1},
            ):
                expect_status(await client.post("/orders", json=invalid_input), 422)
            original = expect_order(await client.post("/orders", json=keyed_input, headers=retry_key), 201)

        async with local_client(path) as restarted:
            retained = expect_order(await restarted.get(f"/orders/{pairs}"), 200)
            replayed = expect_order(
                await restarted.post("/orders", json={**keyed_input, "item": "  pencil  "}, headers=retry_key),
                201,
            )
            if retained != Order(id=pairs, item="notebook", quantity=1) or original != replayed:
                raise RuntimeError("The fresh app did not preserve the order or the retry mapping")

            conflict = await restarted.post("/orders", json={**keyed_input, "quantity": 3}, headers=retry_key)
            expect_status(conflict, 409)
            if expect_order(await restarted.get(f"/orders/{original.id}"), 200) != original:
                raise RuntimeError("The conflicting request changed the original order")

            racing_input = {"item": "ruler", "quantity": 1}
            shared_key = {"Idempotency-Key": "checkout-concurrent"}
            replies = await asyncio.gather(
                restarted.post("/orders", json=racing_input, headers=shared_key),
                restarted.post("/orders", json=racing_input, headers=shared_key),
            )
            first, second = (expect_order(reply, 201) for reply in replies)
            if first != second:
                raise RuntimeError("Concurrent requests with the same key created different orders")

        with open_database(path) as database:
            orders = database.execute("SELECT count(*) FROM orders").fetchone()[0]
            keys = database.execute("SELECT count(*) FROM order_requests").fetchone()[0]
            before_plan, before_orders = lookup_item(database, "pencil")
            create_item_index(database)
            after_plan, after_orders = lookup_item(database, "pencil")
            if (orders, keys) != (pairs + 2, 2):
                raise RuntimeError("The retries or invalid requests wrote extra rows")
            if before_orders != after_orders or after_orders != [(original.id, original.item, original.quantity)]:
                raise RuntimeError("Adding the index changed the order lookup result")
            if "SCAN orders" not in before_plan or "orders_by_item" not in after_plan:
                raise RuntimeError("The item query did not switch from scan to indexed search")

    table = Table(title="SQLite orders: actual file, two app instances, in-process HTTP")
    table.add_column("Check")
    table.add_column("Observed")
    table.add_row("Level 1 create/read workload", f"{pairs * 2} correct replies; missing 404 and invalid 422")
    table.add_row("Quantity too large or item contains NUL", "422, no order created")
    table.add_row("Lookup ID above SQLite integer range", "404")
    table.add_row(f"GET /orders/{pairs} in a fresh app", "200, same record")
    table.add_row("Retry the original key with spaces around the item", f"201, same order ID {replayed.id}")
    table.add_row("Same key, different quantity", f"{conflict.status_code}, original unchanged")
    table.add_row("Two concurrent first requests with one key", f"Both return order ID {first.id}")
    table.add_row("Final rows", f"{orders} orders, {keys} recorded keys")
    table.add_row("Item lookup before index", before_plan)
    table.add_row("Same item lookup after index", after_plan)

    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] The file preserves the record across app launches. "
        "Committing the order and its retry key together protects against repeating the same keyed operation."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the orders persistence lab or serve the local SQLite API.")
    parser.add_argument("--serve", type=Path, metavar="DATABASE")
    parser.add_argument("--port", type=int, default=8000)
    options = parser.parse_args()
    if options.serve is None:
        asyncio.run(exercise())
    else:
        uvicorn.run(create_app(options.serve), host="127.0.0.1", port=options.port)


if __name__ == "__main__":
    main()