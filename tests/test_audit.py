import pytest

from accounts.models import User
from audit.models import AuditLog
from audit.services import record

pytestmark = pytest.mark.django_db


def test_record_writes_one_row():
    user = User.objects.create(email="staff@school.test")

    entry = record(user, AuditLog.Action.UPDATE, target="person", detail="birth date")

    assert AuditLog.objects.count() == 1
    assert entry.user == user
    assert entry.action == "update"
    assert entry.target == "person"
    assert entry.detail == "birth date"
    assert entry.at is not None


def test_rows_are_listed_newest_first():
    user = User.objects.create(email="staff@school.test")
    first = record(user, AuditLog.Action.VIEW)
    second = record(user, AuditLog.Action.VIEW)

    assert list(AuditLog.objects.all()) == [second, first]


def test_row_survives_deletion_of_the_user():
    user = User.objects.create(email="gone@school.test")
    record(user, AuditLog.Action.VIEW)

    user.delete()

    entry = AuditLog.objects.get()
    assert entry.user is None
    assert entry.user_email == "gone@school.test"
