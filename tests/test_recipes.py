"""The committed recipes hold positions and placeholders only. These tests
check them against the field lists without needing the real templates."""

import json
from pathlib import Path

import pytest

from documents.catalogue import PERSONAL_RECORD
from documents.filling.placeholders import find
from documents.filling.values import Values
from documents.formatters import FORMATTERS

RECIPES = Path(__file__).resolve().parent.parent / "documents" / "recipes"
CASES = [
    ("personal-record-edo.json", PERSONAL_RECORD),
]


def load(name):
    return json.loads((RECIPES / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name, entry", CASES)
def test_every_placeholder_in_the_recipe_names_a_field(name, entry):
    values = Values(entry["field_list"], {}, {})
    recipe = load(name)

    assert len(recipe["source_sha256"]) == 64
    for operation in recipe["operations"]:
        for placeholder in find(operation.get("text", "")):
            type_ = values.type_of(placeholder)
            assert type_ is not None, placeholder.raw
            if type_ == "date":
                assert placeholder.formatter in FORMATTERS, placeholder.raw


@pytest.mark.parametrize("name, entry", CASES)
def test_the_recipe_prints_every_required_field(name, entry):
    printed = set()
    for operation in load(name)["operations"]:
        printed |= {p.group or p.name for p in find(operation.get("text", ""))}

    required = {f["name"] for f in entry["field_list"] if f.get("required") or f.get("repeat")}
    assert required <= printed
