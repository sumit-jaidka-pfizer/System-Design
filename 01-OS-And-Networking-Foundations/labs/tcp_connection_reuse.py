import socket
from collections.abc import Iterable
from socketserver import StreamRequestHandler, TCPServer
from threading import Thread

from rich.console import Console
from rich.table import Table


class OrderEcho(StreamRequestHandler):
    timeout = 5

    def handle(self) -> None:
        while line := self.rfile.readline(128):
            if not line.endswith(b"\n"):
                return
            self.wfile.write(line)


def exchange(address: tuple[str, int], messages: Iterable[bytes]) -> int:
    replies = 0
    with socket.create_connection(address, timeout=5) as connection:
        with connection.makefile("rb") as reader:
            for message in messages:
                connection.sendall(message)
                if reader.readline() != message:
                    raise RuntimeError("The echo did not match the order line")
                replies += 1
    return replies


def main() -> None:
    messages = [f"ORDER {order_id}\n".encode("utf-8") for order_id in range(1, 9)]

    with TCPServer(("127.0.0.1", 0), OrderEcho) as server:
        address = ("127.0.0.1", server.server_address[1])
        server_thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        server_thread.start()
        try:
            replies_with_reconnect = sum(exchange(address, (message,)) for message in messages)
            replies_with_reuse = exchange(address, messages)
        finally:
            server.shutdown()
            server_thread.join()

    table = Table(title="The same eight order messages over real loopback TCP")
    table.add_column("Client strategy")
    table.add_column("Connections opened", justify="right")
    table.add_column("Validated replies", justify="right")
    table.add_row("Open per request", str(len(messages)), str(replies_with_reconnect))
    table.add_row("Reuse one connection", "1", str(replies_with_reuse))

    console = Console()
    console.print(table)
    console.print(
        f"[bold yellow]Key Architect Insight:[/bold yellow] Reuse avoided {len(messages) - 1} "
        "connection setups without changing the order messages. This is a count, not a speedup."
    )


if __name__ == "__main__":
    main()