from typing import Any


def include_object(
    object_: Any,
    name: str | None,
    type_: str,
    reflected: bool,
    compare_to: Any | None,
) -> bool:
    return not (
        type_ == "table"
        and name == "nw002_probe"
        and reflected
        and compare_to is None
        and getattr(object_, "schema", None) in {None, "public"}
    )
