import pytest

from accounts.models import User
from accounts.rules import find_allowed_user, is_workspace_account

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


def claims(**changes):
    good = {"email": "staff@school.test", "email_verified": True, "hd": "school.test"}
    good.update(changes)
    return {key: value for key, value in good.items() if value is not ...}


def test_verified_account_on_the_hosted_domain_is_a_workspace_account():
    assert is_workspace_account(claims(), DOMAIN) is True


def test_hosted_domain_and_email_match_ignore_case_and_spaces():
    assert is_workspace_account(claims(hd=" School.TEST "), DOMAIN) is True
    assert is_workspace_account(claims(email="Staff@School.Test"), " SCHOOL.test ") is True


def test_missing_hosted_domain_is_refused():
    assert is_workspace_account(claims(hd=...), DOMAIN) is False
    assert is_workspace_account(claims(hd=None), DOMAIN) is False
    assert is_workspace_account(claims(hd=""), DOMAIN) is False


def test_wrong_hosted_domain_is_refused():
    assert is_workspace_account(claims(hd="example.test"), DOMAIN) is False
    assert is_workspace_account(claims(hd="evilschool.test"), DOMAIN) is False


def test_email_must_be_verified_by_google():
    assert is_workspace_account(claims(email_verified=False), DOMAIN) is False
    assert is_workspace_account(claims(email_verified=...), DOMAIN) is False
    assert is_workspace_account(claims(email_verified=None), DOMAIN) is False


def test_email_verified_must_be_the_boolean_not_a_string():
    assert is_workspace_account(claims(email_verified="true"), DOMAIN) is False
    assert is_workspace_account(claims(email_verified=1), DOMAIN) is False


def test_legacy_verified_key_counts_only_when_the_new_key_is_absent():
    assert is_workspace_account(claims(email_verified=..., verified_email=True), DOMAIN) is True
    assert is_workspace_account(claims(email_verified=False, verified_email=True), DOMAIN) is False
    assert is_workspace_account(claims(email_verified=..., verified_email="true"), DOMAIN) is False


def test_claimed_email_on_another_domain_is_refused():
    assert is_workspace_account(claims(email="staff@example.test"), DOMAIN) is False
    assert is_workspace_account(claims(email="staff@evilschool.test"), DOMAIN) is False
    assert is_workspace_account(claims(email=...), DOMAIN) is False
    assert is_workspace_account(claims(email=None), DOMAIN) is False


def test_missing_claims_are_refused():
    assert is_workspace_account(None, DOMAIN) is False
    assert is_workspace_account({}, DOMAIN) is False
    assert is_workspace_account("hd=school.test", DOMAIN) is False


def test_empty_allowed_domain_allows_nobody():
    assert is_workspace_account(claims(hd="", email="staff@"), "") is False
