from dataclasses import dataclass
from itertools import combinations

from rich.console import Console
from rich.table import Table


@dataclass(frozen=True)
class Order:
    id: int
    item: str
    quantity: int


def apply_create(
    orders_by_key: dict[str, Order], request_key: str, item: str, quantity: int
) -> tuple[int, Order | None]:
    saved = orders_by_key.get(request_key)
    if saved is not None:
        if (saved.item, saved.quantity) != (item, quantity):
            return 409, None
        return 201, saved

    order = Order(id=len(orders_by_key) + 1, item=item, quantity=quantity)
    orders_by_key[request_key] = order
    return 201, order


def count_disjoint_pairs(nodes: str, group_size: int) -> tuple[int, int]:
    groups = [frozenset(group) for group in combinations(nodes, group_size)]
    pairs = list(combinations(groups, 2))
    return sum(left.isdisjoint(right) for left, right in pairs), len(pairs)


def main() -> None:
    orders_by_key: dict[str, Order] = {}
    transitions = Table(title="Apply create requests in order to one register")
    transitions.add_column("Input")
    transitions.add_column("Reply")
    transitions.add_column("Orders saved", justify="right")
    for label, key, quantity, expected in (
        ("New key A, quantity 2", "A", 2, (201, 1, 1)),
        ("Retry key A, quantity 2", "A", 2, (201, 1, 1)),
        ("Reuse key A, quantity 3", "A", 3, (409, None, 1)),
        ("New key B, quantity 2", "B", 2, (201, 2, 2)),
    ):
        status, order = apply_create(orders_by_key, key, "notebook", quantity)
        order_id = order.id if order is not None else None
        count = len(orders_by_key)
        if (status, order_id, count) != expected:
            raise RuntimeError(f"Unexpected state transition for {label}")
        reply = f"{status}, order {order_id}" if order_id is not None else str(status)
        transitions.add_row(label, reply, str(count))

    groups = Table(title="Two distinct groups drawn from the same five replicas")
    groups.add_column("Group size")
    groups.add_column("Disjoint pairs", justify="right")
    groups.add_column("Pairs tested", justify="right")
    for size, expected in ((2, (15, 45)), (3, (0, 45))):
        disjoint, tested = count_disjoint_pairs("ABCDE", size)
        if (disjoint, tested) != expected:
            raise RuntimeError(f"Unexpected intersection count for size {size}")
        groups.add_row(str(size), str(disjoint), str(tested))

    console = Console()
    console.print(transitions)
    console.print(groups)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] A retry need not change the register. "
        "Intersecting groups have a common member, but a protocol still has to use that fact."
    )


if __name__ == "__main__":
    main()