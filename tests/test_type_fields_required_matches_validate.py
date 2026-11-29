"""A field is ``required`` in the field merge exactly when create refuses it empty (#232).

``KBSchema.type_fields`` is the one merge of core, plugin and ``kb.yaml``
field declarations. ``validate_entry`` refuses a name listed in a type's
``required:``, so the merge says it is required too; and a plugin's
``required: true`` is refused the same way.

Oracles: the required names are written out by hand below, from the schemas
each test declares, not read back from the merge under test.
"""

from __future__ import annotations

from typing import Any

import pytest

import pyrite.models  # noqa: F401  (registers core types)
from pyrite.plugins import get_registry
from pyrite.schema.kb_schema import KBSchema

PLUGIN_NAME = "declares_required_232"


class _FieldsPlugin:
    name = PLUGIN_NAME

    def __init__(self, schemas: dict[str, dict[str, dict]]):
        self._schemas = schemas

    def get_field_schemas(self) -> dict[str, dict[str, dict]]:
        return self._schemas


@pytest.fixture
def plugin_fields():
    """Register a `_FieldsPlugin` for one test; unregistered after it."""
    reg = get_registry()
    reg.discover()

    def register(schemas: dict[str, dict[str, dict]]) -> None:
        reg.register(_FieldsPlugin(schemas))

    yield register
    reg._plugins.pop(PLUGIN_NAME, None)
    reg._conformance_cache.pop(PLUGIN_NAME, None)
    reg._aliases_changed()


def _schema(types: dict[str, Any]) -> KBSchema:
    return KBSchema.from_dict({"name": "p", "types": types})


def _marked_required(schema: KBSchema, entry_type: str) -> set[str]:
    return {name for name, f in schema.type_fields(entry_type).items() if f.required}


def _refused(schema: KBSchema, entry_type: str) -> list[str]:
    result = schema.validate_entry(entry_type, {"title": "t"})
    return sorted(e["field"] for e in result["errors"] if e["rule"] == "required")


@pytest.mark.parametrize(
    ("entry_type", "declaration", "required"),
    [
        pytest.param(
            "reading_note",
            {"required": ["title", "source_work"]},
            ["source_work"],
            id="name-listed-in-required-only",
        ),
        pytest.param(
            "event",
            {"required": ["title", "date"]},
            ["date"],
            id="core-type-field-listed-in-required",
        ),
        pytest.param(
            "paper",
            {"required": ["doi"], "fields": {"doi": {"type": "text"}}},
            ["doi"],
            id="typed-field-listed-in-required",
        ),
        pytest.param(
            "paper",
            {"fields": {"doi": {"type": "text", "required": True}}},
            ["doi"],
            id="typed-field-declared-required",
            marks=pytest.mark.control("kb.yaml's own required flag already held"),
        ),
        pytest.param(
            "paper",
            {"required": ["title"], "optional": ["doi"]},
            [],
            id="optional-name",
            marks=pytest.mark.control("an optional name was never required"),
        ),
    ],
)
def test_required_in_the_merge_is_what_validate_refuses(
    entry_type: str, declaration: dict[str, Any], required: list[str]
):
    schema = _schema({entry_type: {"description": "d", **declaration}})

    assert _marked_required(schema, entry_type) == set(required)
    assert _refused(schema, entry_type) == required


def test_marking_a_listed_field_required_leaves_the_kb_declaration_alone():
    schema = _schema({"paper": {"required": ["doi"], "fields": {"doi": {"type": "number"}}}})

    merged = schema.type_fields("paper")["doi"]

    assert (merged.required, merged.field_type) == (True, "number")
    assert schema.types["paper"].fields["doi"].required is False


@pytest.mark.parametrize(
    "types",
    [
        pytest.param({"topic": {"description": "prose only"}}, id="declared-in-kb-yaml"),
        pytest.param({}, id="kb-declares-no-types"),
    ],
)
def test_a_plugin_required_field_is_refused_when_empty(plugin_fields, types):
    plugin_fields({"topic": {"owner": {"type": "text", "required": True}}})
    schema = _schema(types)

    assert _marked_required(schema, "topic") == {"owner"}
    assert _refused(schema, "topic") == ["owner"]
    assert not [
        e
        for e in schema.validate_entry("topic", {"title": "t", "owner": "me"})["errors"]
        if e["rule"] == "required"
    ]


@pytest.mark.control("kb.yaml already replaced the plugin declaration whole")
def test_kb_yaml_redeclaring_a_plugin_field_replaces_its_required_flag(plugin_fields):
    plugin_fields({"topic": {"owner": {"type": "text", "required": True}}})
    schema = _schema({"topic": {"fields": {"owner": {"type": "text"}}}})

    assert _marked_required(schema, "topic") == set()
    assert _refused(schema, "topic") == []


@pytest.mark.control("the required: list already refused it once; no second error")
def test_a_listed_plugin_field_is_refused_once(plugin_fields):
    plugin_fields({"topic": {"owner": {"type": "text", "required": True}}})
    schema = _schema({"topic": {"required": ["owner"]}})

    assert _refused(schema, "topic") == ["owner"]


@pytest.mark.parametrize(
    ("entry_version", "errors", "warnings"),
    [
        pytest.param(0, ["owner"], [], id="unversioned-entry"),
        pytest.param(2, [], ["owner"], id="older-than-the-field"),
        pytest.param(3, ["owner"], [], id="same-version-as-the-field"),
    ],
)
def test_a_plugin_required_field_since_a_version(
    plugin_fields, entry_version: int, errors: list[str], warnings: list[str]
):
    plugin_fields({"topic": {"owner": {"type": "text", "required": True, "since_version": 3}}})
    schema = _schema({"topic": {"description": "d"}})

    result = schema.validate_entry("topic", {"title": "t"}, {"_schema_version": entry_version})

    assert [e["field"] for e in result["errors"] if e["rule"] == "required"] == errors
    assert [w["field"] for w in result["warnings"] if w["rule"] == "required"] == warnings
