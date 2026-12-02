import asyncio

import httpx
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from rich.console import Console
from rich.table import Table


class OrderInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    item: str = Field(min_length=1, max_length=80)
    quantity: int = Field(strict=True, gt=0)


class Order(OrderInput):
    id: int


def create_app() -> FastAPI:
    service = FastAPI(title="Level 1 Orders")
    orders: dict[int, Order] = {}

    @service.post("/orders", status_code=status.HTTP_201_CREATED)
    async def create_order(order_input: OrderInput) -> Order:
        order_id = len(orders) + 1
        order = Order(id=order_id, item=order_input.item, quantity=order_input.quantity)
        orders[order_id] = order
        return order

    @service.get("/orders/{order_id}")
    async def get_order(order_id: int) -> Order:
        order = orders.get(order_id)
        if order is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
        return order

    return service


app = create_app()


async def main() -> None:
    order_input = {"item": "notebook", "quantity": 2}
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://orders.test") as client:
        created = await client.post("/orders", json=order_input)
        created.raise_for_status()
        saved = created.json()
        found = await client.get(f"/orders/{saved['id']}")
        missing = await client.get("/orders/999")
        invalid = await client.post("/orders", json={"item": "notebook", "quantity": 0})

    table = Table(title="Orders API: in-process HTTP contract check")
    table.add_column("Request")
    table.add_column("Expected", justify="right")
    table.add_column("Observed", justify="right")
    for label, expected, response in (
        ("POST /orders (valid order)", 201, created),
        (f"GET /orders/{saved['id']}", 200, found),
        ("GET /orders/999", 404, missing),
        ("POST /orders (quantity zero)", 422, invalid),
    ):
        if response.status_code != expected:
            raise RuntimeError(f"{label}: expected {expected}, got {response.status_code}")
        table.add_row(label, str(expected), str(response.status_code))

    if saved != {"id": 1, **order_input} or found.json() != saved:
        raise RuntimeError("The create and lookup results did not describe the same order")

    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] The client uses status codes and "
        "the returned order ID. It does not need to know that the service stores orders in a dictionary."
    )


if __name__ == "__main__":
    asyncio.run(main())