import pytest
from django.contrib import admin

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


def test_saving_only_the_administrator_flag_also_writes_djangos_flags():
    user = User.objects.create(email="f@example.test", is_administrator=True)

    user.is_administrator = False
    user.save(update_fields=["is_administrator"])
    user.refresh_from_db()

    assert user.is_administrator is False
    assert user.is_staff is False
    assert user.is_superuser is False


def test_saving_only_the_email_also_writes_the_username():
    user = User.objects.create(email="g@example.test")

    user.email = " Renamed@Example.Test "
    user.save(update_fields=("email",))
    user.refresh_from_db()

    assert user.email == "renamed@example.test"
    assert user.username == "renamed@example.test"


def test_saving_other_fields_only_leaves_the_rest_alone():
    user = User.objects.create(email="h@example.test")

    user.role = User.Role.TRANSLATOR
    user.is_administrator = True
    user.save(update_fields=["role"])
    user.refresh_from_db()

    assert user.role == User.Role.TRANSLATOR
    assert user.is_administrator is False
    assert user.is_staff is False


def admin_user_form(email):
    form_class = admin.site._registry[User].get_form(request=None)
    data = {"email": email, "role": User.Role.STAFF, "is_active": "on"}
    return form_class(data=data)


def test_admin_form_reports_duplicate_that_differs_only_by_case_and_spaces():
    User.objects.create(email="dup@school.test")

    form = admin_user_form("  Dup@School.Test ")

    assert form.is_valid() is False
    assert "email" in form.errors


def test_admin_form_normalises_a_new_email():
    form = admin_user_form("New.Person@School.Test")

    assert form.is_valid(), form.errors
    assert form.cleaned_data["email"] == "new.person@school.test"
