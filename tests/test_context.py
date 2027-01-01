import datetime
from decimal import Decimal

import pytest

from documents import context
from documents.models import Document, DocumentType, Variant

from .factories import make_case, personal_record, translator
from .office import FIELDS

pytestmark = pytest.mark.django_db


def test_record_fields_are_read_from_the_case():
    document = personal_record(make_case())

    scalars, groups = context.build(document)

    assert scalars["applicant_name"] == "TEST PERSON ONE"
    assert scalars["applicant_birth_date"] == datetime.date(2003, 5, 17)
    assert scalars["applicant_sex"] == "男 (Male)"
    assert [p["name_en"] for p in groups["family"]] == ["TEST PERSON TWO", "TEST PERSON THREE"]
    assert set(groups["family"][0]) == {
        "name_en", "relationship", "birth_date", "address", "occupation", "marital_label",
    }
    assert [e["place_name"] for e in groups["education"]] == ["Test High School", "Test University"]


def test_a_short_group_is_padded_with_empty_rows():
    document = personal_record(make_case())

    _, groups = context.build(document)

    assert len(groups["employment"]) == 1
    assert len(groups["japan_entries"]) == 2
    assert set(groups["employment"][0].values()) == {None}


def test_typed_values_come_from_the_document_as_python_values():
    student = make_case()
    kind = DocumentType.objects.create(code="test-translation", name="Test", kind="translation")
    variant = Variant.objects.create(document_type=kind, name="standard", field_list=FIELDS)
    document = Document.objects.create(
        student=student, document_type=kind, variant=variant,
        values={"issue_date": "2011-08-20",
                "years": [{"label": "2008-2009", "income": 12000, "rate": "5.50"}]},
    )

    scalars, groups = context.build(document)

    assert scalars["issue_date"] == datetime.date(2011, 8, 20)
    assert scalars["applicant_name"] == "TEST PERSON ONE"
    assert groups["years"][0] == {"label": "2008-2009", "income": 12000, "rate": Decimal("5.50")}
    assert groups["years"][1] == {"label": None, "income": None, "rate": None}


def test_the_translator_name_is_filled_once_approved():
    document = personal_record(make_case())
    assert context.build(document)[0]["translator_name"] == ""

    document.approved_by = translator()

    scalars, _ = context.build(document)
    assert (scalars["translator_name"], scalars["translator_name_kana"]) == ("TEST TRANSLATOR", "テスト")
