from rich.console import Console
from rich.table import Table

from order_state_and_majorities import Order, apply_create

NODES = "ABCDE"
LEADER = "A"
MAJORITY = len(NODES) // 2 + 1
OrderReply = tuple[int, Order | None]


class OrderCluster:
    def __init__(self) -> None:
        self.copies: dict[str, dict[str, Order]] = {node: {} for node in NODES}
        self.partitioned = True

    def reachable_from(self, contact: str) -> str:
        if contact not in self.copies:
            raise ValueError(f"Unknown replica {contact!r}")
        if not self.partitioned:
            return NODES
        return "ABC" if contact in "ABC" else "DE"

    def create(self, contact: str, request_key: str, item: str, quantity: int) -> OrderReply:
        reachable = self.reachable_from(contact)
        if LEADER not in reachable or len(reachable) < MAJORITY:
            return 503, None

        committed = self.copies[LEADER]
        proposed = committed.copy()
        reply = apply_create(proposed, request_key, item, quantity)
        if proposed != committed:
            for node in reachable:
                self.copies[node] = proposed.copy()
        return reply

    def read_strong(self, contact: str, order_id: int) -> OrderReply:
        reachable = self.reachable_from(contact)
        if LEADER not in reachable or len(reachable) < MAJORITY:
            return 503, None
        return self.read_local(LEADER, order_id)

    def read_local(self, node: str, order_id: int) -> OrderReply:
        for order in self.copies[node].values():
            if order.id == order_id:
                return 200, order
        return 404, None

    def heal(self) -> None:
        for node in NODES:
            self.copies[node] = self.copies[LEADER].copy()
        self.partitioned = False

    def order_counts(self) -> tuple[int, ...]:
        return tuple(len(self.copies[node]) for node in NODES)


def main() -> None:
    cluster = OrderCluster()
    key = "checkout-42"
    order = Order(id=1, item="notebook", quantity=2)
    local_before_create = cluster.read_local("D", order.id)
    original_reply = cluster.create("A", key, order.item, order.quantity)
    if original_reply != (201, order):
        raise RuntimeError("The majority should have created the order before the reply was lost")

    table = Table(title="Five replicas split as ABC / DE; first create reply is lost")
    table.add_column("Operation")
    table.add_column("Contact")
    table.add_column("Caller sees")

    def record(label: str, contact: str, actual: OrderReply, expected: OrderReply) -> None:
        if actual != expected:
            raise RuntimeError(f"Unexpected reply for {label} through {contact}: {actual!r}")
        status, saved = actual
        table.add_row(label, contact, f"{status}, order {saved.id}" if saved is not None else str(status))

    record("Local lookup before create (comparison)", "D", local_before_create, (404, None))
    table.add_row("Original create", "A", "Timeout")
    record("Retry same key", "D", cluster.create("D", key, order.item, order.quantity), (503, None))
    record("New key", "D", cluster.create("D", "another-order", "pen", 1), (503, None))
    record("Retry same key", "B", cluster.create("B", key, order.item, order.quantity), (201, order))
    record("Retry key with changed quantity", "B", cluster.create("B", key, order.item, 3), (409, None))
    record("Local lookup after create (comparison)", "D", cluster.read_local("D", order.id), (404, None))
    record("Strong lookup", "D", cluster.read_strong("D", order.id), (503, None))
    record("Strong lookup", "B", cluster.read_strong("B", order.id), (200, order))
    split_counts = cluster.order_counts()

    cluster.heal()
    record("Strong lookup after catch-up", "D", cluster.read_strong("D", order.id), (200, order))
    record("Strong lookup for never-created order 2", "D", cluster.read_strong("D", order.id + 1), (404, None))
    record("Retry same key after catch-up", "D", cluster.create("D", key, order.item, order.quantity), (201, order))
    healed_counts = cluster.order_counts()
    if split_counts != (1, 1, 1, 0, 0) or healed_counts != (1, 1, 1, 1, 1):
        raise RuntimeError("The retry created a duplicate or the copies did not catch up")

    console = Console()
    console.print(table)
    console.print(f"Orders per replica A through E: split {split_counts}; healed {healed_counts}.")
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] A lost reply did not erase the order. "
        "The isolated side gave up successful strong operations rather than guessing from stale copies."
    )


if __name__ == "__main__":
    main()