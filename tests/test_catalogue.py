import importlib

import pytest
from django.apps import apps

from cases.models import School
from documents.catalogue import PERSONAL_RECORD
from documents.fieldlist import missing_required, validate_field_list
from documents.models import DocumentType, Template, Variant

seed = importlib.import_module("documents.migrations.0002_seed_personal_record")

pytestmark = pytest.mark.django_db


def personal_record_variants():
    # Other seeds add their own variants to every test database.
    return Variant.objects.filter(document_type__code="personal-record")


def test_only_a_required_field_in_a_row_can_stop_the_personal_record():
    # Rows as the values builder pads them for a student with no Japanese
    # study, no employment and no past entry into Japan.
    def empty(name):
        group = next(f for f in PERSONAL_RECORD["field_list"] if f["name"] == name)
        return [{inner["name"]: None for inner in group["fields"]} for _ in range(group["min"])]

    scalars = {
        "applicant_name": "TEST PERSON ONE", "applicant_birth_date": "3001-01-01",
        "applicant_sex": "x", "applicant_marital": "x", "applicant_address": "x",
    }
    groups = {
        "education": [dict(empty("education")[0], place_name="Test High School")],
        "family": [dict(empty("family")[0], name_en="TEST PERSON TWO", relationship="FATHER")],
        "japanese_study": empty("japanese_study"),
        "employment": empty("employment"),
        "japan_entries": empty("japan_entries"),
    }

    assert missing_required(PERSONAL_RECORD["field_list"], scalars, groups) == []
    assert len(groups["employment"]) == 1 and len(groups["japan_entries"]) == 2


def test_the_personal_record_field_list_is_valid():
    assert validate_field_list(PERSONAL_RECORD["field_list"], PERSONAL_RECORD["core_fields"]) == []


def test_the_seed_creates_the_personal_record_for_edo():
    variant = Variant.objects.get(document_type__code="personal-record")

    assert variant.name == "Edo Cultural Center"
    assert variant.school.name == "Edo Cultural Center"
    assert variant.document_type.kind == "school_form"
    assert variant.document_type.name == "Personal record (履歴書)"
    assert variant.field_list == PERSONAL_RECORD["field_list"]
    assert variant.document_type.core_fields == ["applicant_name", "applicant_birth_date"]
    variant.full_clean()


def test_undoing_the_seed_removes_what_it_added_and_leaves_the_school():
    seed.remove(apps, None)

    assert not personal_record_variants().exists()
    assert not DocumentType.objects.filter(code="personal-record").exists()
    assert School.objects.filter(name="Edo Cultural Center").exists()


def test_undoing_the_seed_leaves_another_schools_variant():
    document_type = DocumentType.objects.get(code="personal-record")
    other = Variant.objects.create(
        document_type=document_type,
        name="Test School Two",
        school=School.objects.create(name="Test School Two"),
        field_list=PERSONAL_RECORD["field_list"],
    )

    seed.remove(apps, None)

    assert list(personal_record_variants()) == [other]
    assert DocumentType.objects.filter(code="personal-record").exists()


def test_undoing_the_seed_keeps_a_variant_that_has_a_template():
    variant = Variant.objects.get(document_type__code="personal-record")
    # A stored name is enough here: no file is written.
    Template.objects.create(variant=variant, file="templates/0/template.docx")

    seed.remove(apps, None)

    assert Variant.objects.filter(pk=variant.pk).exists()
    assert DocumentType.objects.filter(code="personal-record").exists()


def test_seeding_again_changes_nothing():
    variant = Variant.objects.get(document_type__code="personal-record")
    variant.field_list = PERSONAL_RECORD["field_list"][:2]
    variant.save()

    seed.add(apps, None)

    assert personal_record_variants().count() == 1
    variant.refresh_from_db()
    assert variant.field_list == PERSONAL_RECORD["field_list"][:2]


def test_the_seed_stops_at_a_type_of_this_code_that_is_not_a_school_form():
    seed.remove(apps, None)
    DocumentType.objects.create(code="personal-record", name="Made by hand", kind="translation")

    with pytest.raises(RuntimeError, match="is not a school form"):
        seed.add(apps, None)
    assert not personal_record_variants().exists()
