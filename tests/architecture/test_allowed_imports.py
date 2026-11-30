import sys
from collections.abc import Callable
from typing import Final

import grimp
import pytest

ROOT: Final = "voice_bridge"
FEATURES: Final = f"{ROOT}.features"
LIBRARIES: Final = f"{ROOT}.libraries"
LANGUAGE_EXTENSIONS: Final = frozenset[str]()
DOMAIN_STANDARD_LIBRARY: Final = frozenset(
    {
        "array",
        "collections",
        "dataclasses",
        "datetime",
        "enum",
        "functools",
        "hashlib",
        "itertools",
        "json",
        "math",
        "pathlib",
        "re",
        "typing",
    }
)
SHELL_PACKAGES: Final = frozenset({"anyio"})
PURE_AUDIO: Final = (f"{LIBRARIES}.audio.pcm", f"{LIBRARIES}.audio.wav")


@pytest.fixture(scope="module")
def graph() -> grimp.ImportGraph:
    return grimp.build_graph(ROOT, include_external_packages=True, cache_dir=None)


def _within(module: str, package: str) -> bool:
    return module == package or module.startswith(f"{package}.")


def _feature(module: str) -> str:
    return ".".join(module.split(".")[:3])


def _ability(module: str) -> str:
    return ".".join(module.split(".")[:5])


def _kind(module: str) -> str | None:
    if not _within(module, FEATURES):
        return None
    parts = module.split(".")
    if len(parts) > 3 and parts[3] == "domain":
        return "feature domain"
    if len(parts) > 5 and parts[3] == "abilities":
        return f"ability {parts[5]}"
    return None


def _is_shell(module: str) -> bool:
    parts = module.split(".")
    return _kind(module) == "ability implementation" and len(parts) == 7 and parts[6] == parts[4]


def _shells(graph: grimp.ImportGraph) -> list[str]:
    return sorted(module for module in graph.modules if _is_shell(module))


def _modules_of(graph: grimp.ImportGraph, kind: str) -> list[str]:
    return sorted(module for module in graph.modules if _kind(module) == kind)


def _top(imported: str) -> str:
    return imported.split(".", maxsplit=1)[0]


def _is_reviewed_standard_or_extension(imported: str) -> bool:
    return _top(imported) in DOMAIN_STANDARD_LIBRARY or _top(imported) in LANGUAGE_EXTENSIONS


def _feature_domain_may_import(importer: str, imported: str) -> bool:
    return _is_reviewed_standard_or_extension(imported) or _within(imported, f"{_feature(importer)}.domain")


def _ability_domain_may_import(importer: str, imported: str) -> bool:
    return _feature_domain_may_import(importer, imported) or _within(imported, f"{_ability(importer)}.domain")


def _ability_implementation_may_import(importer: str, imported: str) -> bool:
    feature = _feature(importer)
    return (
        not _within(imported, ROOT)
        or _within(imported, _ability(importer))
        or _within(imported, f"{feature}.domain")
        or _within(imported, f"{feature}.implementation")
        or _within(imported, LIBRARIES)
    )


def _shell_may_import(importer: str, imported: str) -> bool:
    return (
        _ability_domain_may_import(importer, imported)
        or _top(imported) in sys.stdlib_module_names
        or _top(imported) in SHELL_PACKAGES
        or any(_within(imported, library) for library in PURE_AUDIO)
    )


def _forbidden_imports_of(
    graph: grimp.ImportGraph, importers: list[str], may_import: Callable[[str, str], bool]
) -> str:
    return "\n".join(
        f"{importer} -> {imported}"
        for importer in importers
        for imported in sorted(graph.find_modules_directly_imported_by(importer))
        if not may_import(importer, imported)
    )


def _forbidden_imports(graph: grimp.ImportGraph, kind: str, may_import: Callable[[str, str], bool]) -> str:
    return _forbidden_imports_of(graph, _modules_of(graph, kind), may_import)


def test_the_rules_find_feature_domains_ability_domains_and_ability_implementations(graph: grimp.ImportGraph) -> None:
    assert _modules_of(graph, "feature domain")
    assert _modules_of(graph, "ability domain")
    assert _modules_of(graph, "ability implementation")


def test_the_rules_find_the_shell_of_an_ability_in_the_module_named_after_it(graph: grimp.ImportGraph) -> None:
    assert f"{FEATURES}.hearing.abilities.listen.implementation.listen" in _shells(graph)


def test_a_feature_domain_imports_only_the_reviewed_standard_library_and_language_extensions(
    graph: grimp.ImportGraph,
) -> None:
    forbidden = _forbidden_imports(graph, "feature domain", _feature_domain_may_import)
    assert not forbidden, forbidden


def _standard_modules_of_domains(graph: grimp.ImportGraph) -> frozenset[str]:
    return frozenset(
        _top(imported)
        for importer in (*_modules_of(graph, "feature domain"), *_modules_of(graph, "ability domain"))
        for imported in graph.find_modules_directly_imported_by(importer)
        if _top(imported) in sys.stdlib_module_names
    )


def test_every_standard_module_a_domain_may_import_is_imported_by_one(graph: grimp.ImportGraph) -> None:
    assert _standard_modules_of_domains(graph) >= DOMAIN_STANDARD_LIBRARY


def test_an_ability_domain_imports_only_what_a_feature_domain_may_and_its_own_feature_domain(
    graph: grimp.ImportGraph,
) -> None:
    forbidden = _forbidden_imports(graph, "ability domain", _ability_domain_may_import)
    assert not forbidden, forbidden


def test_an_ability_implementation_imports_only_its_ability_its_feature_libraries_and_outside_packages(
    graph: grimp.ImportGraph,
) -> None:
    forbidden = _forbidden_imports(graph, "ability implementation", _ability_implementation_may_import)
    assert not forbidden, forbidden


def test_the_mumble_adapter_is_built_only_where_the_settings_choose_the_transport(graph: grimp.ImportGraph) -> None:
    assert graph.find_modules_that_directly_import(f"{FEATURES}.transport.abilities.carry.implementation.mumble") == {
        f"{ROOT}.entrypoints.transport"
    }


def test_the_mumble_connection_is_opened_only_where_the_settings_choose_the_transport(
    graph: grimp.ImportGraph,
) -> None:
    assert graph.find_modules_that_directly_import(
        f"{FEATURES}.transport.abilities.carry.implementation.mumble_connection"
    ) == {f"{ROOT}.entrypoints.transport"}


def test_a_shell_imports_only_its_domains_the_pure_audio_libraries_and_anyio(graph: grimp.ImportGraph) -> None:
    forbidden = _forbidden_imports_of(graph, _shells(graph), _shell_may_import)
    assert not forbidden, forbidden


def _importers_from_outside(graph: grimp.ImportGraph, package: str) -> set[str]:
    return {
        importer
        for module in graph.modules
        if _within(module, package)
        for importer in graph.find_modules_that_directly_import(module)
        if not _within(importer, package)
    }


def test_the_recording_is_plugged_in_only_where_the_settings_choose_it(graph: grimp.ImportGraph) -> None:
    assert _importers_from_outside(graph, f"{FEATURES}.recording") == {f"{ROOT}.entrypoints.recording"}
