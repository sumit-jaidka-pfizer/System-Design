from collections import deque

from rich.console import Console
from rich.table import Table


class TokenBucket:
    def __init__(self, capacity: int, tokens_per_second: int) -> None:
        self.capacity_units = capacity * 1000
        self.credit_units = self.capacity_units
        self.tokens_per_second = tokens_per_second
        self.last_ms = 0

    def allow(self, now_ms: int) -> bool:
        self.credit_units = min(
            self.capacity_units,
            self.credit_units + (now_ms - self.last_ms) * self.tokens_per_second,
        )
        self.last_ms = now_ms
        if self.credit_units < 1000:
            return False
        self.credit_units -= 1000
        return True


class SlidingWindow:
    def __init__(self, limit: int, window_ms: int) -> None:
        self.limit = limit
        self.window_ms = window_ms
        self.admitted: deque[int] = deque()

    def allow(self, now_ms: int) -> bool:
        while self.admitted and self.admitted[0] <= now_ms - self.window_ms:
            self.admitted.popleft()
        if len(self.admitted) >= self.limit:
            return False
        self.admitted.append(now_ms)
        return True


def main() -> None:
    arrivals = ((0, 6), (500, 2), (750, 1), (1000, 4))
    bucket = TokenBucket(capacity=4, tokens_per_second=4)
    window = SlidingWindow(limit=4, window_ms=1000)
    table = Table(title="Same burst, two admission rules for one caller")
    table.add_column("Time (ms)", justify="right")
    table.add_column("Arrivals", justify="right")
    table.add_column("Token bucket admits", justify="right")
    table.add_column("Sliding window admits", justify="right")

    results = []
    for now_ms, requests in arrivals:
        bucket_admitted = sum(bucket.allow(now_ms) for _ in range(requests))
        window_admitted = sum(window.allow(now_ms) for _ in range(requests))
        results.append((bucket_admitted, window_admitted))
        table.add_row(str(now_ms), str(requests), str(bucket_admitted), str(window_admitted))

    if results != [(4, 4), (2, 0), (1, 0), (1, 4)]:
        raise RuntimeError("The admitted counts did not match the two policies")

    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] A refill budget and a rolling count are not "
        "the same promise. These are admission counts from a simulated clock, not CPU benchmarks."
    )


if __name__ == "__main__":
    main()