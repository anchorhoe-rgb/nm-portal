import copy
import json

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import User
from audit.models import AuditLog
from cases.models import School
from documents import workflow
from documents.models import DocumentType, GeneratedFile, Template, Variant

from .factories import add_template, make_case, personal_record, translator
from .office import CUSTOM_PART, FIELDS, custom_properties_xml, make_docx, make_xlsx, para

pytestmark = pytest.mark.django_db


@pytest.fixture
def school_form():
    return DocumentType.objects.create(
        code="test-form", name="Test form", kind="school_form",
        core_fields=["applicant_name"],
    )


@pytest.fixture
def variant(school_form):
    school = School.objects.get(name="Edo Cultural Center")
    return Variant.objects.create(document_type=school_form, name="Test school", school=school, field_list=FIELDS)


def upload(tmp_path, body, name="template.docx", extra=None):
    # The name is the upload's only: a long one need not exist on disk.
    path = make_docx(tmp_path / "upload.docx", body, extra=extra)
    return SimpleUploadedFile(name, path.read_bytes())


def test_document_type_codes_are_unique(school_form):
    with pytest.raises(IntegrityError):
        DocumentType.objects.create(code="test-form", name="Again", kind="school_form")


def test_a_variant_checks_its_field_list_and_core_fields(school_form, variant):
    variant.full_clean()

    variant.field_list = [f for f in FIELDS if f["name"] != "applicant_name"]
    with pytest.raises(ValidationError, match="Core field 'applicant_name' is missing"):
        variant.full_clean()

    variant.field_list = [{"name": "Bad Name"}]
    with pytest.raises(ValidationError, match="lower-case"):
        variant.full_clean()


def test_a_school_form_needs_a_school_and_a_translation_takes_none(school_form, variant):
    variant.school = None
    with pytest.raises(ValidationError, match="needs a school"):
        variant.full_clean()

    translation = DocumentType.objects.create(code="tax", name="Tax", kind="translation")
    wrong = Variant(document_type=translation, name="standard", school=School.objects.first(), field_list=FIELDS)
    with pytest.raises(ValidationError, match="needs a school"):
        wrong.full_clean()


def test_template_versions_count_up_per_variant(variant, tmp_path):
    first = Template.objects.create(variant=variant, file=upload(tmp_path, para("{{applicant_name}}")))
    second = Template.objects.create(variant=variant, file=upload(tmp_path, para("{{applicant_name}}")))

    assert (first.version, second.version) == (1, 2)
    assert variant.templates.first() == second
    assert first.file.name.startswith(f"templates/{variant.pk}/")
    assert first.file.name.endswith(".docx")


def test_a_template_is_checked_against_the_field_list_before_it_is_saved(variant, tmp_path):
    good = Template(variant=variant, file=upload(tmp_path, para("{{applicant_name}}")))
    bad = Template(variant=variant, file=upload(tmp_path, para("{{shoe_size}}")))

    good.clean()
    good.save()
    with pytest.raises(ValidationError, match="not in the field list"):
        bad.clean()
    assert good.file.read()[:2] == b"PK"


def test_the_admin_accepts_a_good_template_and_refuses_a_bad_one(client, variant, tmp_path):
    admin = User.objects.create(email="admin@school.test", is_administrator=True)
    client.force_login(admin)
    add = reverse("admin:documents_template_add")

    refused = client.post(add, {"variant": variant.pk, "file": upload(tmp_path, para("{{shoe_size}}"))})
    accepted = client.post(add, {"variant": variant.pk, "file": upload(tmp_path, para("{{applicant_name}}"))})

    assert refused.status_code == 200
    assert b"not in the field list" in refused.content
    assert accepted.status_code == 302
    template = Template.objects.get()
    assert (template.version, template.uploaded_by) == (1, admin)


def test_the_admin_refuses_a_bad_field_list(client, school_form):
    admin = User.objects.create(email="admin@school.test", is_administrator=True)
    client.force_login(admin)

    response = client.post(
        reverse("admin:documents_variant_add"),
        {"document_type": school_form.pk, "name": "x", "school": School.objects.first().pk,
         "field_list": '[{"name": "Bad Name"}]'},
    )

    assert response.status_code == 200
    assert b"lower-case" in response.content
    assert not Variant.objects.filter(name="x").exists()


def test_staff_cannot_open_the_catalogue_admin(client):
    client.force_login(User.objects.create(email="staff@school.test"))

    assert client.get(reverse("admin:documents_variant_changelist")).status_code == 302


def admin_client(client):
    client.force_login(User.objects.create(email="admin@school.test", is_administrator=True))
    return client


@pytest.mark.parametrize("core_fields", ['"abc"', '{"a": 1}', "[1]", "null"])
def test_the_admin_refuses_core_fields_that_are_not_a_list_of_names(client, core_fields):
    response = admin_client(client).post(
        reverse("admin:documents_documenttype_add"),
        {"code": "x", "name": "X", "kind": "translation", "core_fields": core_fields},
    )

    assert response.status_code == 200
    assert not DocumentType.objects.filter(code="x").exists()


def test_a_template_over_the_upload_limit_is_refused(client, variant, tmp_path, settings):
    settings.MAX_UPLOAD_BYTES = 40
    too_large = Template(variant=variant, file=upload(tmp_path, para("{{applicant_name}}")))

    with pytest.raises(ValidationError, match="too large"):
        too_large.clean()

    response = admin_client(client).post(
        reverse("admin:documents_template_add"),
        {"variant": variant.pk, "file": upload(tmp_path, para("{{applicant_name}}"))},
    )
    assert response.status_code == 200
    assert b"too large" in response.content
    assert not Template.objects.exists()


@pytest.mark.parametrize("name", ["TEST PERSON ONE のテンプレート.docx", "あ" * 100 + ".docx", "TEMPLATE.DOCX"])
def test_the_stored_name_takes_only_the_kind_of_file_from_the_upload(client, variant, tmp_path, name):
    response = admin_client(client).post(
        reverse("admin:documents_template_add"),
        {"variant": variant.pk, "file": upload(tmp_path, para("{{applicant_name}}"), name=name)},
    )

    assert response.status_code == 302
    assert Template.objects.get().file.name == f"templates/{variant.pk}/template.docx"


def test_two_templates_of_one_variant_are_stored_apart(variant, tmp_path):
    first = Template.objects.create(variant=variant, file=upload(tmp_path, para("{{applicant_name}}")))
    second = Template.objects.create(variant=variant, file=upload(tmp_path, para("{{applicant_name}}")))

    assert first.file.name != second.file.name
    assert second.file.name.endswith(".docx")


def test_a_file_with_no_placeholders_is_not_a_template(client, variant, tmp_path):
    # A finished document uploaded by mistake must never become the template.
    with pytest.raises(ValidationError, match="no placeholders"):
        Template(variant=variant, file=upload(tmp_path, para("Plain text"))).clean()

    workbook = make_xlsx(tmp_path / "plain.xlsx", ["Plain text"], {"A1": 0})
    with pytest.raises(ValidationError, match="no placeholders"):
        Template(variant=variant, file=SimpleUploadedFile("plain.xlsx", workbook.read_bytes())).clean()

    response = admin_client(client).post(
        reverse("admin:documents_template_add"),
        {"variant": variant.pk, "file": upload(tmp_path, para("Plain text"))},
    )
    assert response.status_code == 200
    assert b"no placeholders" in response.content
    assert not Template.objects.exists()


def test_a_part_that_is_not_utf8_is_refused_with_a_message(variant, tmp_path):
    path = make_docx(tmp_path / "in.docx", "", extra={"word/document.xml": "{{applicant_name}}".encode("utf-16")})
    template = Template(variant=variant, file=SimpleUploadedFile("in.docx", path.read_bytes()))

    with pytest.raises(ValidationError, match="not written the way Word and Excel write it"):
        template.clean()


def test_a_template_is_refused_while_the_variant_field_list_is_not_valid(school_form, tmp_path):
    school = School.objects.first()
    broken = Variant.objects.create(
        document_type=school_form, name="broken", school=school, field_list=[{"name": "a", "repeat": True}]
    )

    with pytest.raises(ValidationError, match="field list is not valid"):
        Template(variant=broken, file=upload(tmp_path, para("{{applicant_name}}"))).clean()


def test_a_template_cannot_be_deleted_in_the_admin(client, variant, tmp_path):
    template = Template.objects.create(variant=variant, file=upload(tmp_path, para("{{applicant_name}}")))
    client = admin_client(client)

    delete = client.post(reverse("admin:documents_template_delete", args=[template.pk]), {"post": "yes"})
    changelist = reverse("admin:documents_template_changelist")
    bulk = client.post(changelist, {"action": "delete_selected", "_selected_action": [template.pk], "post": "yes"})

    assert delete.status_code == 403
    assert b"delete_selected" not in client.get(changelist).content
    assert bulk.status_code != 500
    assert Template.objects.filter(pk=template.pk).exists()


def test_an_upload_with_comments_or_tracked_changes_is_refused(variant, tmp_path):
    # Word may have saved the file again after it was prepared.
    from .office import make_docx

    for name, content in [
        ("word/comments.xml", "<w:comments/>"),
        ("word/header1.xml", "<w:hdr><w:p><w:r><w:delText>old</w:delText></w:r></w:p></w:hdr>"),
    ]:
        path = make_docx(tmp_path / "in.docx", para("{{applicant_name}}"), extra={name: content})
        template = Template(variant=variant, file=SimpleUploadedFile("in.docx", path.read_bytes()))

        with pytest.raises(ValidationError):
            template.clean()


def test_an_upload_with_custom_document_properties_is_refused(client, variant, tmp_path):
    # Word may have saved the file again after it was prepared.
    body = para("{{applicant_name}}")
    with_one = {CUSTOM_PART: custom_properties_xml("OLD PROPERTY")}
    with_none = {CUSTOM_PART: custom_properties_xml()}
    client = admin_client(client)
    add = reverse("admin:documents_template_add")

    with pytest.raises(ValidationError, match="has custom document properties"):
        Template(variant=variant, file=upload(tmp_path, body, extra=with_one)).clean()
    refused = client.post(add, {"variant": variant.pk, "file": upload(tmp_path, body, extra=with_one)})

    assert refused.status_code == 200
    assert b"docProps/custom.xml: the file has custom document properties" in refused.content
    assert b"OLD" not in refused.content
    assert not Template.objects.exists()

    accepted = client.post(add, {"variant": variant.pk, "file": upload(tmp_path, body, extra=with_none)})

    assert accepted.status_code == 302
    assert Template.objects.count() == 1


# --- a field list edited in the admin ---


def approved_with_a_file(tmp_path, approver):
    """An approved personal record with one generated file."""
    document = personal_record(make_case())
    template = add_template(document.variant, tmp_path, para("{{applicant_name}}"))
    workflow.approve(document, approver)
    generated = GeneratedFile.objects.create(document=document, template=template, office_file="x.docx")
    return document, generated


def save_variant(client, variant, field_list):
    return client.post(
        reverse("admin:documents_variant_change", args=[variant.pk]),
        {"document_type": variant.document_type_id, "name": variant.name, "school": variant.school_id,
         "field_list": json.dumps(field_list)},
    )


def test_a_changed_field_list_sends_approved_documents_back_for_approval(client, tmp_path):
    approver = translator()
    document, generated = approved_with_a_file(tmp_path, approver)
    other, _ = approved_with_a_file(tmp_path, approver)
    waiting = personal_record(make_case())
    variant = document.variant
    changed = copy.deepcopy(variant.field_list)
    changed[0]["label"] = "Name in full"
    admin = User.objects.create(email="admin@school.test", is_administrator=True)
    client.force_login(admin)

    response = save_variant(client, variant, changed)

    assert response.status_code == 302
    variant.refresh_from_db()
    assert variant.field_list == changed
    for approved in (document, other):
        approved.refresh_from_db()
        assert (approved.status, approved.approved_by, approved.approved_at) == ("entered", None, None)
        entry = AuditLog.objects.get(document=approved)
        assert (entry.user, entry.action, entry.target, entry.student) == (
            admin, "update", "document", approved.student,
        )
        assert entry.detail == "approval withdrawn: variant.field_list"
    generated.refresh_from_db()
    assert generated.out_of_date is True
    # A document that was not approved has no approval to withdraw.
    assert not AuditLog.objects.filter(document=waiting).exists()


def test_saving_a_variant_without_changing_its_field_list_withdraws_nothing(client, tmp_path):
    document, generated = approved_with_a_file(tmp_path, translator())
    variant = document.variant
    client = admin_client(client)

    response = save_variant(client, variant, variant.field_list)

    assert response.status_code == 302
    document.refresh_from_db()
    generated.refresh_from_db()
    assert document.status == "approved"
    assert generated.out_of_date is False
    assert not AuditLog.objects.filter(document=document).exists()


def test_the_stored_field_list_is_read_under_lock_from_the_variant_table_alone(client, tmp_path):
    # A lock on a query that joins another table would lock that table's rows too.
    document, _ = approved_with_a_file(tmp_path, translator())
    variant = document.variant
    client = admin_client(client)

    with CaptureQueriesContext(connection) as queries:
        response = save_variant(client, variant, variant.field_list)

    assert response.status_code == 302
    locked = [
        query["sql"] for query in queries
        if query["sql"].startswith('SELECT "documents_variant"."field_list"')
    ]
    assert len(locked) == 1
    assert "JOIN" not in locked[0] and "documents_documenttype" not in locked[0]
    if connection.features.has_select_for_update:
        # PostgreSQL in CI proves the lock; SQLite has no row locks to ask for.
        assert "FOR UPDATE" in locked[0]


def test_a_new_variant_is_created_in_the_admin_and_withdraws_nothing(client, school_form, tmp_path):
    document, generated = approved_with_a_file(tmp_path, translator())

    response = admin_client(client).post(
        reverse("admin:documents_variant_add"),
        {"document_type": school_form.pk, "name": "Made-up layout",
         "school": School.objects.first().pk, "field_list": json.dumps(FIELDS)},
    )

    assert response.status_code == 302
    assert Variant.objects.get(name="Made-up layout").field_list == FIELDS
    document.refresh_from_db()
    generated.refresh_from_db()
    assert (document.status, generated.out_of_date) == ("approved", False)
    assert not AuditLog.objects.filter(action="update").exists()


def test_a_field_list_the_admin_refuses_withdraws_nothing(client, tmp_path):
    document, generated = approved_with_a_file(tmp_path, translator())
    client = admin_client(client)

    response = save_variant(client, document.variant, [{"name": "Bad Name"}])

    assert response.status_code == 200
    document.refresh_from_db()
    assert document.status == "approved"


def test_a_field_list_change_is_undone_when_the_audit_row_fails(client, tmp_path, monkeypatch):
    document, generated = approved_with_a_file(tmp_path, translator())
    variant = document.variant
    before = copy.deepcopy(variant.field_list)
    changed = copy.deepcopy(before)
    changed[0]["label"] = "Name in full"
    client = admin_client(client)

    def failing_record(*args, **kwargs):
        raise RuntimeError("made up: the audit row failed")

    monkeypatch.setattr("documents.staleness.record", failing_record)
    with pytest.raises(RuntimeError):
        save_variant(client, variant, changed)

    variant.refresh_from_db()
    document.refresh_from_db()
    generated.refresh_from_db()
    assert variant.field_list == before
    assert (document.status, generated.out_of_date) == ("approved", False)
