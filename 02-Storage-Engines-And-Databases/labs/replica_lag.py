from rich.console import Console
from rich.table import Table


def read_views(order_id: int, read_seconds: tuple[int, ...], apply_at: int) -> list[tuple[int, bool, bool]]:
    primary = {order_id}
    follower: set[int] = set()
    observations = []
    for read_second in read_seconds:
        if read_second >= apply_at:
            follower.add(order_id)
        observations.append((read_second, order_id in primary, order_id in follower))
    return observations


def client_result(reply_at: int, deadline: int, *, lost_reply: bool = False) -> str:
    if lost_reply or reply_at > deadline:
        return f"Timeout at {deadline} s"
    return f"Success at {reply_at} s"


def main() -> None:
    committed_at = 0
    copied_at = 4
    deadline = 3

    reads = Table(title="Order 42 commits on the primary at 0 s, reaches the follower at 4 s")
    reads.add_column("Read at")
    reads.add_column("Primary")
    reads.add_column("Follower")
    for second, primary_has_order, follower_has_order in read_views(42, (0, 2, 4), copied_at):
        reads.add_row(
            f"{second} s",
            "Found" if primary_has_order else "Missing",
            "Found" if follower_has_order else "Missing",
        )

    replies = Table(title="Same committed write, different reply conditions")
    replies.add_column("Condition")
    replies.add_column("Reply ready at")
    replies.add_column("Client observes")
    for label, reply_at, lost_reply in (
        ("Reply after primary commit", committed_at, False),
        ("Wait for follower to apply", copied_at, False),
        ("Reply after primary commit, but reply is lost", committed_at, True),
    ):
        replies.add_row(label, f"{reply_at} s", client_result(reply_at, deadline, lost_reply=lost_reply))

    console = Console()
    console.print(reads)
    console.print(replies)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] A follower can miss an order the primary already has. "
        "A timeout describes what the client observed, not whether the primary wrote the order."
    )


if __name__ == "__main__":
    main()