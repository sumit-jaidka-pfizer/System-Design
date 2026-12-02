import asyncio

from fakeredis import FakeAsyncRedis
from rich.console import Console
from rich.table import Table


async def cold_wave(client_count: int, *, share_fill: bool) -> int:
    key = "order:42"
    answer = "order 42: one notebook"
    all_missed = asyncio.Barrier(client_count)
    origin_reads = 0
    pending: asyncio.Task[str] | None = None

    async with FakeAsyncRedis(decode_responses=True) as cache:
        async def fill() -> str:
            nonlocal origin_reads
            origin_reads += 1
            await cache.set(key, answer, ex=30)
            return answer

        async def lookup() -> str:
            nonlocal pending
            saved = await cache.get(key)
            if saved is not None:
                return saved
            await all_missed.wait()
            if not share_fill:
                return await fill()
            if pending is None:
                pending = asyncio.create_task(fill())
            return await pending

        async with asyncio.timeout(5):
            replies = await asyncio.gather(*(lookup() for _ in range(client_count)))
            reads_after_cold_wave = origin_reads
            warm_reply = await lookup()
        if replies != [answer] * client_count or warm_reply != answer or origin_reads != reads_after_cold_wave:
            raise RuntimeError("The lookups did not get matching results or the warm read missed")
    return origin_reads


def early_refresh_chance(remaining_seconds: float, window_seconds: float) -> float:
    return min(1.0, max(0.0, 1.0 - remaining_seconds / window_seconds))


async def main() -> None:
    clients = 8
    table = Table(title="Eight clients hit the same empty order cache")
    table.add_column("Miss policy")
    table.add_column("Origin reads", justify="right")
    for label, share_fill, expected in (("Each client fills", False, 8), ("Share one fill", True, 1)):
        reads = await cold_wave(clients, share_fill=share_fill)
        if reads != expected:
            raise RuntimeError(f"Expected {expected} origin reads for {label}, got {reads}")
        table.add_row(label, str(reads))

    refresh = Table(title="Optional early-refresh decision with a 4-second window and draw 0.25")
    refresh.add_column("Seconds left", justify="right")
    refresh.add_column("Chance to refresh", justify="right")
    refresh.add_column("Refresh now?")
    for remaining_seconds in (5, 2, 0):
        chance = early_refresh_chance(remaining_seconds, 4)
        refresh.add_row(str(remaining_seconds), f"{chance:.0%}", "Yes" if 0.25 < chance else "No")

    console = Console()
    console.print(table)
    console.print(refresh)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] Sharing a fill changes the number of origin reads, "
        "not the order returned. This uses a fake Redis cache, a counted origin, and a controlled cold wave."
    )


if __name__ == "__main__":
    asyncio.run(main())