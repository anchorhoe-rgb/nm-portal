import pytest
from django.core.management import call_command

from accounts.models import User

pytestmark = pytest.mark.django_db


def test_invite_creates_a_user_with_no_usable_password():
    call_command("invite", "New.Person@School.Test")

    user = User.objects.get(email="new.person@school.test")
    assert user.role == User.Role.STAFF
    assert user.is_administrator is False
    assert user.has_usable_password() is False


def test_invite_can_set_role_and_administrator():
    call_command("invite", "t@school.test", "--role", "translator", "--administrator")

    user = User.objects.get(email="t@school.test")
    assert user.role == User.Role.TRANSLATOR
    assert user.is_administrator is True
    assert user.is_staff is True


def test_invite_updates_an_existing_user_and_reactivates_them():
    User.objects.create(email="back@school.test", is_active=False)

    call_command("invite", "back@school.test", "--role", "translator")

    user = User.objects.get(email="back@school.test")
    assert user.is_active is True
    assert user.role == User.Role.TRANSLATOR
    assert User.objects.count() == 1
