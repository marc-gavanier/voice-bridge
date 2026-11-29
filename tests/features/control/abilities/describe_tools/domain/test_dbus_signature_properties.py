from hypothesis import given
from hypothesis import strategies as st

from voice_bridge.features.control.abilities.describe_tools.domain.dbus_signature import schema_of

BASIC = st.sampled_from(list("ybnqiuxtdsog"))


def array(item: str) -> str:
    return f"a{item}"


def dictionary(entry: tuple[str, str]) -> str:
    return f"a{{{entry[0]}{entry[1]}}}"


def structure(members: list[str]) -> str:
    return f"({''.join(members)})"


def containers(inner: st.SearchStrategy[str]) -> st.SearchStrategy[str]:
    return st.one_of(
        inner.map(array),
        st.tuples(BASIC, inner).map(dictionary),
        st.lists(inner, min_size=1, max_size=4).map(structure),
    )


CARRIED = st.recursive(st.one_of(BASIC, st.just("v")), containers, max_leaves=12)


@given(CARRIED)
def test_every_type_without_a_file_descriptor_has_a_schema(signature: str) -> None:
    assert schema_of(signature) is not None


@given(CARRIED, CARRIED)
def test_a_file_descriptor_inside_any_structure_has_no_schema(before: str, after: str) -> None:
    assert schema_of(f"({before}h{after})") is None
