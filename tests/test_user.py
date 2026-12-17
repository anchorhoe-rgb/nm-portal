import pytest

from accounts.models import User

pytestmark = pytest.mark.django_db


def test_email_is_lowercased_and_used_as_username():
    user = User.objects.create(email="  Staff.One@Example.Test ")

    assert user.email == "staff.one@example.test"
    assert user.username == "staff.one@example.test"


def test_default_role_is_staff_without_admin_access():
    user = User.objects.create(email="a@example.test")

    assert user.role == User.Role.STAFF
    assert user.is_administrator is False
    assert user.is_staff is False
    assert user.is_superuser is False


def test_administrator_flag_grants_admin_access():
    user = User.objects.create(email="b@example.test", is_administrator=True)

    assert user.is_staff is True
    assert user.is_superuser is True


def test_removing_administrator_flag_removes_admin_access():
    user = User.objects.create(email="c@example.test", is_administrator=True)

    user.is_administrator = False
    user.save()
    user.refresh_from_db()

    assert user.is_staff is False
    assert user.is_superuser is False


def test_is_translator():
    staff = User.objects.create(email="d@example.test")
    translator = User.objects.create(email="e@example.test", role=User.Role.TRANSLATOR)

    assert staff.is_translator is False
    assert translator.is_translator is True
