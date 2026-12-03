from collections.abc import Iterator
from itertools import islice

from rich import print as rich_print
from rich.table import Table


class PagedOrders:
    def __init__(self, pages: tuple[tuple[str, ...], ...]) -> None:
        self.pages = pages
        self.pages_read = 0

    def __iter__(self) -> Iterator[str]:
        for page in self.pages:
            self.pages_read += 1
            yield from page


def main() -> None:
    pages = (("101", "102"), ("103",), ("104", "105"))
    eager = PagedOrders(pages)
    first_eager = list(eager)[:2]

    lazy = PagedOrders(pages)
    cursor = iter(lazy)
    assert lazy.pages_read == 0
    first_lazy = list(islice(cursor, 2))
    first_lazy_reads = lazy.pages_read
    assert first_eager == first_lazy == ["101", "102"]
    assert (eager.pages_read, first_lazy_reads) == (3, 1)
    assert list(cursor) == ["103", "104", "105"] and lazy.pages_read == 3
    assert list(cursor) == []

    table = Table("How caller asks for two orders", "Order IDs", "Pages visited to answer")
    table.add_row("Turn everything into a list, then slice", ", ".join(first_eager), str(eager.pages_read))
    table.add_row("Take two from the iterator", ", ".join(first_lazy), str(first_lazy_reads))
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "The caller can ask for one more item without knowing how pages are stored.")


if __name__ == "__main__":
    main()