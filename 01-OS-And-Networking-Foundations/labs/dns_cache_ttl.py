from rich.console import Console
from rich.table import Table

OLD_ADDRESS = "192.0.2.10"
NEW_ADDRESS = "192.0.2.20"


def simulate_answers(query_seconds: tuple[int, ...], change_second: int, ttl: int) -> tuple[list[str], int]:
    cached_address: str | None = None
    valid_until = 0
    upstream_queries = 0
    answers = []
    for query_second in query_seconds:
        if cached_address is None or query_second >= valid_until:
            cached_address = OLD_ADDRESS if query_second < change_second else NEW_ADDRESS
            valid_until = query_second + ttl
            upstream_queries += 1
        answers.append(cached_address)
    return answers, upstream_queries


def main() -> None:
    query_seconds = (0, 2, 4, 6, 8, 10, 12)
    change_second = 5

    table = Table(title="Simulated DNS lookups; the orders address changes at 5 s")
    table.add_column("Cache policy")
    table.add_column("Queries to source", justify="right")
    table.add_column("Old answers after change", justify="right")
    table.add_column("First new answer", justify="right")

    for label, ttl in (("No cache", 0), ("Cache for 10 s", 10)):
        answers, upstream_queries = simulate_answers(query_seconds, change_second, ttl)
        observed = list(zip(query_seconds, answers, strict=True))
        stale = sum(when >= change_second and address == OLD_ADDRESS for when, address in observed)
        first_new = next(when for when, address in observed if address == NEW_ADDRESS)
        table.add_row(label, str(upstream_queries), str(stale), f"{first_new} s")

    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] Caching cuts queries to the source, "
        "but an answer can remain old until its lifetime ends. No real DNS queries were sent."
    )


if __name__ == "__main__":
    main()