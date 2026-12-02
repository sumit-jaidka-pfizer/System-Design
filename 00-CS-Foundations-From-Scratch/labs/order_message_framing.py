import socket
from collections.abc import Iterable, Iterator

from rich.console import Console
from rich.table import Table


def receive_chunks(payload: bytes) -> Iterator[bytes]:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(5)
        with socket.create_connection(listener.getsockname(), timeout=5) as client:
            receiver, _ = listener.accept()
            with receiver:
                receiver.settimeout(5)
                client.sendall(payload)
                client.shutdown(socket.SHUT_WR)
                while chunk := receiver.recv(4):
                    yield chunk


def frame_reads(chunks: Iterable[bytes]) -> Iterator[tuple[bytes, list[str]]]:
    pending = b""
    for chunk in chunks:
        pending += chunk
        ready: list[str] = []
        while b"\n" in pending:
            line, _, pending = pending.partition(b"\n")
            ready.append(line.decode("utf-8"))
        yield chunk, ready

    if pending:
        raise ValueError("The stream ended before an order's closing newline")


def main() -> None:
    messages = ("ORDER 42", "ORDER 43")
    payload = ("\n".join(messages) + "\n").encode("utf-8")
    reads = list(frame_reads(receive_chunks(payload)))
    decoded_messages = tuple(order for _, ready in reads for order in ready)
    if decoded_messages != messages:
        raise RuntimeError("The receiver did not recover both orders")

    table = Table(title=f"One TCP byte stream carrying {len(payload)} bytes")
    table.add_column("Read", justify="right")
    table.add_column("Bytes from recv(4)")
    table.add_column("Orders ready at this read")
    for read_number, (chunk, ready) in enumerate(reads, start=1):
        table.add_row(str(read_number), repr(chunk), ", ".join(ready) or "-")

    console = Console()
    console.print(table)
    console.print(
        f"[bold yellow]Key Architect Insight:[/bold yellow] {len(decoded_messages)} orders "
        f"arrived across {len(reads)} reads. A newline completes an order; a read does not."
    )


if __name__ == "__main__":
    main()