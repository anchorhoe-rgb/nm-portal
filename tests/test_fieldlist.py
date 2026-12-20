import copy
import pytest

from documents.fieldlist import validate_field_list

from .office import FIELDS


def changed(position, **changes):
    """FIELDS with one field changed."""
    fields = copy.deepcopy(FIELDS)
    fields[position].update(changes)
    return fields


def test_a_good_field_list_has_no_errors():
    assert validate_field_list(FIELDS, core_fields=["applicant_name"]) == []


@pytest.mark.parametrize(
    "fields, expected",
    [
        ("not a list", "must be a list"),
        (changed(0, name="Applicant Name"), "lower-case"),
        (FIELDS + [FIELDS[0]], "appears twice"),
        (changed(0, name="translator_name"), "reserved"),
        (changed(0, label=""), "needs a label"),
        (changed(0, type="money"), "type must be one of"),
        (changed(0, required="yes"), "required must be true or false"),
        (changed(0, colour="red"), "unknown keys colour"),
        (changed(0, source={"kind": "record", "path": "applicant.password"}), "unknown record path"),
        (changed(0, source={"kind": "record", "path": "applicant.birth_date"}), "type must be date"),
        (changed(0, source={"kind": "typed", "compare": "family"}), "unknown record path to compare"),
        # A path that is not text is an error, not a crash.
        (changed(0, source={"kind": "record", "path": ["applicant", "name_en"]}), "unknown record path"),
        (changed(0, source={"kind": "typed", "compare": {"path": "applicant.name_en"}}),
         "unknown record path to compare"),
        (changed(3, source={"kind": "record", "path": ["family"]}), "must be a record list"),
        (changed(0, source={"kind": "guess"}), "source must have kind"),
        (changed(2, convert="name"), "convert must be"),
        (changed(3, min=3, max=2), "min and max"),
        (changed(3, source={"kind": "record", "path": "applicant.name_en"}), "must be a record list"),
        (changed(3, fields=[]), "at least one field"),
        (changed(3, fields=[{"name": "shoe_size", "label": "Shoe", "type": "text", "required": False}]),
         "has no such field"),
        (changed(4, fields=[{"name": "label", "label": "Year", "type": "text", "required": True,
                             "source": {"kind": "typed"}}]), "takes its source from the group"),
    ],
)
def test_a_bad_field_list_is_reported(fields, expected):
    errors = validate_field_list(fields)

    assert any(expected in error for error in errors), errors


def test_a_missing_core_field_is_reported():
    assert validate_field_list(FIELDS, core_fields=["taxpayer_name"]) == [
        "Core field 'taxpayer_name' is missing."
    ]


@pytest.mark.parametrize("core_fields", ["applicant_name", {"applicant_name": True}, 5, None])
def test_core_fields_that_are_not_a_list_are_reported(core_fields):
    assert validate_field_list(FIELDS, core_fields=core_fields) == [
        "The core fields must be a list of field names."
    ]


def test_a_core_field_that_is_not_a_name_is_reported():
    assert validate_field_list(FIELDS, core_fields=[["applicant_name"]]) == [
        "Core field '['applicant_name']' is missing."
    ]
