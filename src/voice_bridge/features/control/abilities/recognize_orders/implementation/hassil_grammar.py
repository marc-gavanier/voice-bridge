from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import home_assistant_intents
from hassil import Intents, recognize_best
from hassil.intents import SlotList, TextSlotList

from voice_bridge.features.control.abilities.recognize_orders.domain.direct_orders import Intent, Named

if TYPE_CHECKING:
    from collections.abc import Mapping

NAME: Final = "name"
OWN: Final = "voice_bridge"
EMPTY_LISTS: Final = ("area", "floor")
AREA: Final = "area"
HERE: Final = {AREA: OWN}


@dataclass(frozen=True, slots=True, kw_only=True)
class HassilGrammar:
    intents: Intents
    slot_lists: dict[str, SlotList]

    def __call__(self, text: str, /) -> Intent | None:
        result = recognize_best(
            text, self.intents, slot_lists=self.slot_lists, intent_context=HERE, best_metadata_key=OWN
        )
        if result is None:
            return None
        values = {name: cast("object", entity.value) for name, entity in result.entities.items()}
        slots = tuple((name, float(value)) for name, value in values.items() if isinstance(value, int | float))
        tool = values.get(NAME)
        return Intent(name=result.intent.name, tool=None if tool is None else str(tool), slots=slots)


def _own(sentences: Mapping[str, tuple[str, ...]], domains: Mapping[str, str]) -> dict[str, object]:
    return {
        intent: {
            "data": [
                {"sentences": list(each), "requires_context": {"domain": [domains[intent]]}, "metadata": {OWN: True}}
            ]
        }
        for intent, each in sentences.items()
        if each
    }


def _names(named: tuple[Named, ...]) -> TextSlotList:
    return TextSlotList.from_tuples(
        ((each.alias, each.alias, {"domain": domain}) for each in named for domain in each.domains),
        allow_template=False,
        name=NAME,
    )


def hassil_grammar(
    language: str,
    own: Mapping[str, tuple[str, ...]],
    domains: Mapping[str, str],
    named: tuple[Named, ...],
) -> HassilGrammar:
    shared = cast("dict[str, object]", home_assistant_intents.get_intents(language) or {"intents": {}})
    published = cast("dict[str, object]", shared["intents"])
    kept = {intent: data for intent, data in published.items() if intent in domains}
    data = {**shared, "language": language, "intents": {**kept, **_own(own, domains)}}
    empty = {name: TextSlotList(name=name, values=[]) for name in EMPTY_LISTS}
    return HassilGrammar(intents=Intents.from_dict(data), slot_lists={**empty, NAME: _names(named)})
