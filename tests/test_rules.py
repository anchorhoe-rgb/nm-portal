import pytest

from accounts.models import User
from accounts.rules import find_allowed_user

pytestmark = pytest.mark.django_db
DOMAIN = "school.test"


def test_invited_active_user_on_the_domain_is_allowed():
    user = User.objects.create(email="staff@school.test")

    assert find_allowed_user("staff@school.test", DOMAIN) == user


def test_match_ignores_case_and_surrounding_spaces():
    user = User.objects.create(email="staff@school.test")

    assert find_allowed_user("  Staff@School.TEST ", DOMAIN) == user


def test_address_on_another_domain_is_refused_even_if_invited():
    User.objects.create(email="someone@gmail.test")

    assert find_allowed_user("someone@gmail.test", DOMAIN) is None


def test_domain_must_match_exactly_not_as_a_suffix():
    User.objects.create(email="x@evilschool.test")

    assert find_allowed_user("x@evilschool.test", "school.test") is None


def test_uninvited_address_on_the_domain_is_refused():
    assert find_allowed_user("stranger@school.test", DOMAIN) is None


def test_inactive_user_is_refused():
    User.objects.create(email="left@school.test", is_active=False)

    assert find_allowed_user("left@school.test", DOMAIN) is None


def test_empty_address_is_refused():
    assert find_allowed_user("", DOMAIN) is None
    assert find_allowed_user(None, DOMAIN) is None
