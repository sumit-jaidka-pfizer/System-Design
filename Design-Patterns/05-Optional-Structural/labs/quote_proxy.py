from typing import Protocol

from rich import print as rich_print
from rich.table import Table


class QuoteSource(Protocol):
    def quote(self, order_id: str) -> int: ...


class Carrier:
    def __init__(self) -> None:
        self.fees = {"101": 500}
        self.calls = 0

    def quote(self, order_id: str) -> int:
        self.calls += 1
        return self.fees[order_id]


class CachedQuotes:
    def __init__(self, source: QuoteSource) -> None:
        self.source = source
        self.saved: dict[str, int] = {}

    def quote(self, order_id: str) -> int:
        if order_id not in self.saved:
            self.saved[order_id] = self.source.quote(order_id)
        return self.saved[order_id]


def two_quotes(source: QuoteSource) -> tuple[int, int]:
    return source.quote("101"), source.quote("101")


def main() -> None:
    direct = Carrier()
    behind_proxy = Carrier()
    proxy = CachedQuotes(behind_proxy)
    direct_before = two_quotes(direct)
    proxy_before = two_quotes(proxy)
    assert direct_before == proxy_before == (500, 500)

    direct.fees["101"] = behind_proxy.fees["101"] = 700
    direct_after = direct.quote("101")
    proxy_after = proxy.quote("101")
    assert (direct_after, proxy_after) == (700, 500)
    assert (direct.calls, behind_proxy.calls) == (3, 1)

    table = Table("Way to get quote", "First two (cents)", "After rate change (cents)", "Carrier calls")
    table.add_row("Direct", str(direct_before), str(direct_after), str(direct.calls))
    table.add_row("Cached proxy", str(proxy_before), str(proxy_after), str(behind_proxy.calls))
    rich_print(table)
    rich_print("[bold yellow]Key Architect Insight[/bold yellow]: "
               "A proxy can skip access to the carrier, but the cached price may be stale.")


if __name__ == "__main__":
    main()