from pydantic import BaseModel, ConfigDict, ValidationError
from rich.console import Console
from rich.table import Table


class OrderV1(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    item: str
    quantity: int


class StrictOrderV1(OrderV1):
    model_config = ConfigDict(extra="forbid")


class OrderV2(OrderV1):
    packing_status: str | None = None


class RequiredStatusOrderV2(OrderV1):
    packing_status: str | None


def main() -> None:
    original = '{"id":42,"item":"notebook","quantity":2}'
    added_field = '{"id":42,"item":"notebook","quantity":2,"packing_status":"queued"}'
    null_status = '{"id":42,"item":"notebook","quantity":2,"packing_status":null}'
    renamed_field = '{"id":42,"product":"notebook","quantity":2}'
    cases: tuple[tuple[str, type[OrderV1], str, bool], ...] = (
        ("Old tolerant reader, added field", OrderV1, added_field, True),
        ("Old strict reader, added field", StrictOrderV1, added_field, False),
        ("New reader, old reply", OrderV2, original, True),
        ("Status required, old reply", RequiredStatusOrderV2, original, False),
        ("Status required, explicit null", RequiredStatusOrderV2, null_status, True),
        ("Old reader, renamed item field", OrderV1, renamed_field, False),
    )

    table = Table(title="Old and new clients read stored examples of orders replies")
    table.add_column("Client and reply")
    table.add_column("Result")
    for label, reader, body, expected in cases:
        try:
            order = reader.model_validate_json(body)
        except ValidationError:
            accepted = False
            result = "Rejected"
        else:
            accepted = True
            if (order.id, order.item, order.quantity) != (42, "notebook", 2):
                raise RuntimeError("The reader changed the existing fields")
            result = "Accepted"
            if isinstance(order, (OrderV2, RequiredStatusOrderV2)):
                if order.packing_status is not None:
                    raise RuntimeError("Expected the packing status to be unknown")
                result = "Accepted; packing status unknown"

        if accepted != expected:
            raise RuntimeError(f"Unexpected validation result: {label}")
        table.add_row(label, result)

    console = Console()
    console.print(table)
    console.print(
        "[bold yellow]Key Architect Insight:[/bold yellow] Compatibility depends on what the reader "
        "requires and tolerates. This experiment validates JSON directly; it does not deploy services."
    )


if __name__ == "__main__":
    main()