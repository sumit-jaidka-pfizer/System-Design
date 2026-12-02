from rich.console import Console
from rich.table import Table


def main() -> None:
    reading = 42
    binary_payload = bytes([reading])
    text_payload = str(reading).encode("utf-8")
    single_digit_text = "5".encode("utf-8")

    table = Table(title="Writing and reading numbers as bytes")
    table.add_column("Written as")
    table.add_column("Read as")
    table.add_column("Bits")
    table.add_column("Bytes", justify="right")
    table.add_column("Value", justify="right")

    for written_as, read_as, payload, decoded in (
        ("Unsigned byte", "Unsigned byte", binary_payload, binary_payload[0]),
        ("UTF-8 decimal", "UTF-8 decimal", text_payload, int(text_payload.decode("utf-8"))),
        ("UTF-8 decimal", "UTF-8 decimal", single_digit_text, int(single_digit_text.decode("utf-8"))),
        ("UTF-8 decimal", "Unsigned byte", single_digit_text, single_digit_text[0]),
    ):
        bits = " ".join(f"{byte_value:08b}" for byte_value in payload)
        table.add_row(written_as, read_as, bits, str(len(payload)), str(decoded))

    ratio = len(text_payload) / len(binary_payload)
    console = Console()
    console.print(table)
    console.print(
        f"[bold yellow]Key Architect Insight:[/bold yellow] Text uses {ratio:g}x "
        f"as many payload bytes for {reading}. A valid byte count does not prove "
        "that the reader used the right format."
    )


if __name__ == "__main__":
    main()