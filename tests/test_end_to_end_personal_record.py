"""The personal record from start to download, through the screens, with a
made-up case and a template built here."""

import io
import zipfile
from pathlib import Path

import pytest
from django.urls import reverse

from audit.models import AuditLog
from documents import pdf
from documents.models import Document

from .factories import PERSONAL_RECORD_BODY, add_template, make_case, personal_record_variant, staff, translator
from .test_document_views import seen_on_page

pytestmark = pytest.mark.django_db


@pytest.fixture
def fake_libreoffice(monkeypatch):
    def convert(src, outdir):
        made = Path(outdir) / (Path(src).stem + ".pdf")
        made.write_bytes(b"%PDF-1.7 fake")
        return made

    monkeypatch.setattr(pdf, "available", lambda: True)
    monkeypatch.setattr(pdf, "convert_to_pdf", convert)


def downloaded_text(response, part):
    # Reading a download to its end closes it: the test client sees to that.
    # A second close() would drop the test's connection on PostgreSQL.
    with zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))) as archive:
        return archive.read(part).decode("utf-8")


def test_personal_record_from_the_case_record_to_the_files(client, tmp_path, fake_libreoffice):
    student = make_case()
    add_template(personal_record_variant(), tmp_path, PERSONAL_RECORD_BODY)
    clerk, checker = staff(), translator()

    # Staff start the form for the application to Edo Cultural Center.
    client.force_login(clerk)
    client.post(
        reverse("documents:start_school_form", args=[student.pk]),
        {"application": student.applications.get().pk, "variant": personal_record_variant().pk},
    )
    document = Document.objects.get()
    detail = reverse("documents:detail", args=[document.pk])
    generate = reverse("documents:generate", args=[document.pk])

    # It cannot be generated before a translator approves it.
    assert b"Only an approved document" in client.post(generate, follow=True).content

    # The translator finds it in the queue, opens it and approves what the
    # review screen showed.
    client.force_login(checker)
    assert detail.encode() in client.get(reverse("documents:approval_queue")).content
    client.post(reverse("documents:approve", args=[document.pk]), {"seen": seen_on_page(client, document)})

    # Staff generate and download both files.
    client.force_login(clerk)
    client.post(generate)
    generated = document.generated_files.get()
    office = client.get(reverse("documents:download", args=[generated.pk, "office"]))
    text = downloaded_text(office, "word/document.xml")
    assert "Name: TEST PERSON ONE" in text
    assert "<w:t>2003</w:t>" in text and "<w:t>05</w:t>" in text and "<w:t>17</w:t>" in text
    assert "男 (Male) / 未婚 (Unmarried) / 1 Test Street, Test Township" in text
    assert text.index("Test High School") < text.index("Test University")
    assert text.index("TEST PERSON TWO") < text.index("TEST PERSON THREE")
    assert "FATHER" in text and "MOTHER" in text and "既婚 (Married)" in text
    assert text.count("<w:tr>") == 3 + 6 and "{{" not in text
    pdf_file = client.get(reverse("documents:download", args=[generated.pk, "pdf"]))
    assert b"".join(pdf_file.streaming_content) == b"%PDF-1.7 fake"
    document.refresh_from_db()
    assert document.state == "generated"

    # A change to a fact the form prints sends it back for approval.
    mother = student.people.get(role="mother")
    client.post(
        reverse("cases:child_edit", args=[student.pk, "person", mother.pk]),
        {"role": "mother", "name_en": "TEST PERSON THREE", "gender": "female",
         "birth_date": "1974-08-23", "marital_status": "married", "occupation": "Nurse",
         "sort_order": 2},
    )
    document.refresh_from_db()
    assert document.state == "entered"
    assert client.get(reverse("documents:download", args=[generated.pk, "office"])).status_code == 404

    # Every step left a row in the history, and no row holds a value.
    actions = set(AuditLog.objects.filter(document=document).values_list("action", "target"))
    assert actions == {
        ("create", "document"), ("view", "document"), ("approve", "document"),
        ("create", "generated_file"), ("view", "generated_file"), ("update", "document"),
    }
    withdrawn = AuditLog.objects.get(document=document, action="update")
    assert withdrawn.detail == "approval withdrawn: person.occupation"
    assert not AuditLog.objects.filter(detail__icontains="TEST PERSON").exists()
