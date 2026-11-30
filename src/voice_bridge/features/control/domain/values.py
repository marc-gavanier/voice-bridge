from typing import TypeIs


def is_listing(value: object) -> TypeIs[list[object] | tuple[object, ...]]:
    return isinstance(value, list | tuple)


def is_document(value: object) -> TypeIs[dict[str, object]]:
    return isinstance(value, dict)


def texts_of(values: list[object] | tuple[object, ...]) -> tuple[str, ...] | None:
    texts = tuple(each for each in values if isinstance(each, str))
    return texts if len(texts) == len(values) else None
