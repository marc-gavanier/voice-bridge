import ast
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Final

SOURCE: Final = Path(__file__).parents[2] / "src" / "voice_bridge"
SETTINGS: Final = SOURCE / "configuration"
FETCHERS: Final = frozenset(
    {
        "faster_whisper.WhisperModel",
        "hf_hub_download",
        "huggingface_hub.hf_hub_download",
        "huggingface_hub.snapshot_download",
        "pooch.retrieve",
        "snapshot_download",
    }
)
IDENTIFIER: Final = re.compile(r"://|[0-9a-f]{40}|\.(onnx|safetensors|bin|pt|gguf)$")

type Fetch = tuple[str, int, str]


def _sources() -> list[Path]:
    return sorted(path for path in SOURCE.rglob("*.py") if not path.is_relative_to(SETTINGS))


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _parameters(function: ast.FunctionDef | ast.AsyncFunctionDef) -> frozenset[str]:
    arguments = function.args
    return frozenset(argument.arg for argument in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs))


def _fetched(call: ast.Call) -> tuple[ast.expr, ...] | None:
    callee = ast.unparse(call.func)
    given = (*call.args, *(keyword.value for keyword in call.keywords))
    if callee in FETCHERS:
        return given
    if callee in {"partial", "functools.partial"} and call.args and ast.unparse(call.args[0]) in FETCHERS:
        return given[1:]
    return None


def _from_the_caller(argument: ast.expr, parameters: frozenset[str]) -> bool:
    match argument:
        case ast.Name(id=name):
            return name in parameters
        case ast.Constant(value=value):
            return not isinstance(value, str)
        case _:
            return False


def _functions(path: Path) -> Iterator[ast.FunctionDef | ast.AsyncFunctionDef]:
    return (node for node in ast.walk(_tree(path)) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef))


def _calls(function: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[ast.Call]:
    return (node for node in ast.walk(function) if isinstance(node, ast.Call))


def _fetches(path: Path) -> Iterator[Fetch]:
    return (
        (
            f"{path.relative_to(SOURCE)}:{call.lineno}",
            sum(not _from_the_caller(argument, _parameters(function)) for argument in arguments),
            ast.unparse(call),
        )
        for function in _functions(path)
        for call in _calls(function)
        if (arguments := _fetched(call)) is not None
    )


def _all_fetches() -> list[Fetch]:
    return [fetch for path in _sources() for fetch in _fetches(path)]


def _identifiers(path: Path) -> Iterator[str]:
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and IDENTIFIER.search(node.value):
            yield f"{path.relative_to(SOURCE)}:{node.lineno} {node.value!r}"


def test_the_rule_finds_where_models_are_fetched() -> None:
    assert _all_fetches()


def test_a_model_is_fetched_only_with_identifiers_its_caller_passes_from_the_settings() -> None:
    hard_coded = "\n".join(f"{where} {call}" for where, outside, call in _all_fetches() if outside)
    assert not hard_coded, hard_coded


def test_no_source_outside_the_settings_writes_a_models_address_digest_or_file() -> None:
    written = "\n".join(identifier for path in _sources() for identifier in _identifiers(path))
    assert not written, written
