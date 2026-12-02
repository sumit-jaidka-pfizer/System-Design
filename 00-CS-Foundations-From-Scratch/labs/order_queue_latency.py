from statistics import mean

from rich.console import Console
from rich.table import Table


def simulate_queue(arrivals_ms: list[int], service_ms: int) -> list[int]:
    next_free_ms = 0
    latencies_ms = []
    for arrival_ms in arrivals_ms:
        start_ms = max(arrival_ms, next_free_ms)
        next_free_ms = start_ms + service_ms
        latencies_ms.append(next_free_ms - arrival_ms)
    return latencies_ms


def nearest_rank(samples_ms: list[int], percentile: int) -> int:
    if not samples_ms or not 1 <= percentile <= 100:
        raise ValueError("Provide at least one sample and a percentile from 1 through 100")
    rank = (percentile * len(samples_ms) + 99) // 100
    return sorted(samples_ms)[rank - 1]


def main() -> None:
    window_ms = 1000
    service_ms = 5
    spaced_arrivals = list(range(0, window_ms, 10))
    burst_arrivals = [0] * len(spaced_arrivals)

    table = Table(title="Simulated order queue: one worker, 5 ms of work per order")
    table.add_column("Arrivals")
    table.add_column(f"Done in {window_ms / 1000:g} s", justify="right")
    table.add_column("Last finish", justify="right")
    table.add_column("Mean ms", justify="right")
    table.add_column("P50 ms", justify="right")
    table.add_column("P95 ms", justify="right")
    table.add_column("P99 ms", justify="right")

    p99_by_pattern = []
    for pattern, arrivals in (("Every 10 ms", spaced_arrivals), ("All at once", burst_arrivals)):
        latencies = simulate_queue(arrivals, service_ms)
        finish_times = [
            arrival + latency
            for arrival, latency in zip(arrivals, latencies, strict=True)
        ]
        completed = sum(finish_ms <= window_ms for finish_ms in finish_times)
        p99 = nearest_rank(latencies, 99)
        p99_by_pattern.append(p99)
        table.add_row(
            pattern,
            str(completed),
            f"{max(finish_times)} ms",
            f"{mean(latencies):.1f}",
            str(nearest_rank(latencies, 50)),
            str(nearest_rank(latencies, 95)),
            str(p99),
        )

    spaced_p99, burst_p99 = p99_by_pattern
    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] Both runs completed the same number "
        f"of orders in one simulated second, but the burst's p99 was {burst_p99 / spaced_p99:g}x "
        "as large because orders waited their turn."
    )


if __name__ == "__main__":
    main()