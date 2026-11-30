import json
from pathlib import Path

from voice_bridge.features.control.abilities.authorize_tools.domain.authorization import (
    acceptance,
    holds,
    refusal,
    signature,
)
from voice_bridge.features.control.abilities.authorize_tools.implementation.ledger_file import LedgerFile
from voice_bridge.features.control.domain.tool import McpServer, Tool

CHRONO = Tool(
    alias="chrono",
    mcp=McpServer(command="chrono", args=("mcp",)),
    command=None,
    dbus=None,
    dbus_path=None,
    dbus_description=(),
    desktop=None,
    launch=(),
)
GREP = Tool(
    alias="grep", command="grep", mcp=None, dbus=None, dbus_path=None, dbus_description=(), desktop=None, launch=()
)
DECLARED = {"alias": "chrono", "command": None, "dbus": None, "mcp": {"args": ["mcp"], "command": "chrono"}}
PARAMETERS = {"properties": {"at": {"type": "number"}}, "type": "object"}
START = signature("start", {"type": "object", "properties": {"at": {"type": "number"}}})


def test_no_file_means_no_choice_yet(tmp_path: Path) -> None:
    assert LedgerFile(tmp_path / "sheets" / "authorizations.state.json").load() == {}


def test_choices_saved_are_loaded_back(tmp_path: Path) -> None:
    ledger = LedgerFile(tmp_path / "sheets" / "authorizations.state.json")
    choices = {"chrono": acceptance(CHRONO, "sha256:1", (START,)), "grep": refusal(GREP)}
    ledger.save(choices)
    assert ledger.load() == choices


def test_the_file_shows_each_choice_as_plain_json(tmp_path: Path) -> None:
    path = tmp_path / "authorizations.state.json"
    LedgerFile(path).save({"chrono": acceptance(CHRONO, "sha256:1", (START,))})
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "tools": {
            "chrono": {
                "decision": "accepted",
                "declaration": {"alias": "chrono", "mcp": {"args": ["mcp"], "command": "chrono"}},
                "program": "sha256:1",
                "commands": [
                    {"name": "start", "parameters": {"properties": {"at": {"type": "number"}}, "type": "object"}}
                ],
            }
        }
    }


def test_an_acceptance_saved_before_new_keys_existed_still_holds(tmp_path: Path) -> None:
    path = tmp_path / "authorizations.state.json"
    choice: dict[str, object] = {"decision": "accepted", "declaration": DECLARED, "program": None, "commands": []}
    _ = path.write_text(json.dumps({"tools": {"chrono": choice}}), encoding="utf-8")
    assert holds(CHRONO, LedgerFile(path).load()["chrono"])


def test_saving_leaves_no_draft_behind(tmp_path: Path) -> None:
    path = tmp_path / "authorizations.state.json"
    LedgerFile(path).save({"grep": refusal(GREP)})
    assert [each.name for each in tmp_path.iterdir()] == ["authorizations.state.json"]
