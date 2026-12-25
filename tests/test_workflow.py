import pytest

from accounts.models import User
from documents import workflow
from documents.models import Document, GeneratedFile

from .factories import add_template, make_case, personal_record, staff, translator
from .office import para

pytestmark = pytest.mark.django_db


@pytest.fixture
def document():
    return personal_record(make_case())


def test_a_translator_approves_an_entered_document(document):
    user = translator()

    workflow.approve(document, user)

    document.refresh_from_db()
    assert (document.status, document.approved_by) == ("approved", user)
    assert document.approved_at is not None


def test_staff_cannot_approve(document):
    with pytest.raises(workflow.WorkflowError, match="Only a translator"):
        workflow.approve(document, staff())
    document.refresh_from_db()
    assert document.status == "entered"


def test_a_translator_without_a_printed_name_cannot_approve(document):
    user = translator()
    user.printed_name = "  "
    user.save()

    with pytest.raises(workflow.WorkflowError, match="printed name"):
        workflow.approve(document, user)
    document.refresh_from_db()
    assert (document.status, document.approved_by) == ("entered", None)


def test_only_an_entered_document_can_be_approved(document):
    user = translator()
    workflow.approve(document, user)

    with pytest.raises(workflow.WorkflowError, match="Only an entered document"):
        workflow.approve(document, user)


def test_sending_back_returns_to_entered_and_flags_the_files(document, tmp_path):
    user = translator()
    template = add_template(document.variant, tmp_path, para("{{applicant_name}}"))
    workflow.approve(document, user)
    generated = GeneratedFile.objects.create(document=document, template=template, office_file="x.docx")

    workflow.send_back(document, user)

    document.refresh_from_db()
    generated.refresh_from_db()
    assert (document.status, document.approved_by, document.approved_at) == ("entered", None, None)
    assert generated.out_of_date is True


def test_staff_cannot_send_back_and_only_approved_documents_go_back(document):
    with pytest.raises(workflow.WorkflowError, match="Only an approved document"):
        workflow.send_back(document, translator())
    with pytest.raises(workflow.WorkflowError, match="Only a translator"):
        workflow.send_back(document, staff())


# --- the copy in hand may be older than the row ---


def other_translator():
    return User.objects.create(
        email="translator.two@school.test", role="translator", printed_name="TEST TRANSLATOR TWO"
    )


def current_file(document, tmp_path):
    template = add_template(document.variant, tmp_path, para("{{applicant_name}}"))
    return GeneratedFile.objects.create(document=document, template=template, office_file="x.docx")


def test_reopening_an_entered_document_flags_its_files_and_keeps_it_entered(document, tmp_path):
    generated = current_file(document, tmp_path)

    workflow.reopen(document)

    document.refresh_from_db()
    generated.refresh_from_db()
    assert document.status == "entered"
    assert generated.out_of_date is True


def test_a_second_approval_from_an_older_copy_is_refused(document):
    first = translator()
    older = Document.objects.get(pk=document.pk)
    workflow.approve(document, first)
    assert older.status == "entered"

    with pytest.raises(workflow.WorkflowError, match="Only an entered document"):
        workflow.approve(older, other_translator())

    document.refresh_from_db()
    assert document.approved_by == first


def test_reopening_from_an_older_copy_still_withdraws_the_approval(document, tmp_path):
    older = Document.objects.get(pk=document.pk)
    workflow.approve(document, translator())
    generated = current_file(document, tmp_path)
    assert older.status == "entered"

    workflow.reopen(older)

    document.refresh_from_db()
    generated.refresh_from_db()
    assert (document.status, document.approved_by, document.approved_at) == ("entered", None, None)
    assert generated.out_of_date is True
    assert (older.status, older.approved_by) == ("entered", None)


def test_reopen_says_whether_it_withdrew_an_approval(document):
    older = Document.objects.get(pk=document.pk)
    assert workflow.reopen(document) is False

    workflow.approve(document, translator())
    assert older.status == "entered"

    # Decided from the row, not from the copy in hand.
    assert workflow.reopen(older) is True
    assert workflow.reopen(older) is False


def test_sending_back_from_an_older_copy_is_refused_once_it_was_reopened(document):
    user = translator()
    workflow.approve(document, user)
    older = Document.objects.get(pk=document.pk)
    workflow.reopen(document)

    with pytest.raises(workflow.WorkflowError, match="Only an approved document"):
        workflow.send_back(older, user)


def test_locking_keeps_values_the_caller_has_not_saved_yet(document):
    workflow.approve(document, translator())
    document.values = {"note": "changed"}

    workflow.reopen(document)

    assert document.values == {"note": "changed"}


# serialized_rollback puts the seeded rows back for the tests that follow.
@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_each_step_works_outside_a_transaction(tmp_path):
    document = personal_record(make_case())
    user = translator()

    workflow.approve(document, user)
    workflow.send_back(document, user)
    workflow.approve(document, user)
    workflow.reopen(document)

    document.refresh_from_db()
    assert (document.status, document.approved_by) == ("entered", None)


# serialized_rollback puts the seeded rows back for the tests that follow.
@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_a_reopen_that_fails_half_way_changes_nothing(tmp_path, monkeypatch):
    document = personal_record(make_case())
    workflow.approve(document, translator())
    generated = current_file(document, tmp_path)

    def fail(self, *args, **kwargs):
        raise RuntimeError("the save failed")

    monkeypatch.setattr(Document, "save", fail)
    with pytest.raises(RuntimeError):
        workflow.reopen(document)
    monkeypatch.undo()

    generated.refresh_from_db()
    assert generated.out_of_date is False
    assert Document.objects.get(pk=document.pk).status == "approved"
