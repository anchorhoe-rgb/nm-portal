from types import SimpleNamespace

import pytest
from allauth.core.exceptions import ImmediateHttpResponse
from django.test import RequestFactory

from accounts.adapters import AccountAdapter, WorkspaceAdapter
from accounts.models import User

pytestmark = pytest.mark.django_db


def good_claims(email):
    """What Google says about a verified Workspace account at this address."""
    return {"email": email, "email_verified": True, "hd": email.rpartition("@")[2]}


class FakeSocialLogin:
    def __init__(self, email, is_existing=False, claims=None):
        self.user = SimpleNamespace(email=email)
        self.account = SimpleNamespace(
            extra_data=good_claims(email) if claims is None else claims
        )
        self.is_existing = is_existing
        self.connected_to = None

    def connect(self, request, user):
        self.connected_to = user


@pytest.fixture
def request_(settings):
    settings.WORKSPACE_DOMAIN = "school.test"
    return RequestFactory().get("/accounts/google/login/callback/")


def test_invited_user_is_connected_on_first_sign_in(request_):
    user = User.objects.create(email="staff@school.test")
    login = FakeSocialLogin("staff@school.test")

    WorkspaceAdapter().pre_social_login(request_, login)

    assert login.connected_to == user


def test_returning_user_is_not_connected_again(request_):
    User.objects.create(email="staff@school.test")
    login = FakeSocialLogin("staff@school.test", is_existing=True)

    WorkspaceAdapter().pre_social_login(request_, login)

    assert login.connected_to is None


def test_uninvited_address_is_refused_with_403(request_):
    login = FakeSocialLogin("stranger@school.test")

    with pytest.raises(ImmediateHttpResponse) as caught:
        WorkspaceAdapter().pre_social_login(request_, login)

    assert caught.value.response.status_code == 403
    assert login.connected_to is None


def test_address_outside_the_domain_is_refused(request_):
    User.objects.create(email="someone@gmail.test")
    login = FakeSocialLogin("someone@gmail.test")

    with pytest.raises(ImmediateHttpResponse):
        WorkspaceAdapter().pre_social_login(request_, login)


def test_deactivated_returning_user_is_refused(request_):
    User.objects.create(email="left@school.test", is_active=False)
    login = FakeSocialLogin("left@school.test", is_existing=True)

    with pytest.raises(ImmediateHttpResponse):
        WorkspaceAdapter().pre_social_login(request_, login)


def test_invited_user_without_hosted_domain_is_refused(request_):
    User.objects.create(email="staff@school.test")
    claims = {"email": "staff@school.test", "email_verified": True}
    login = FakeSocialLogin("staff@school.test", claims=claims)

    with pytest.raises(ImmediateHttpResponse) as caught:
        WorkspaceAdapter().pre_social_login(request_, login)

    assert caught.value.response.status_code == 403
    assert login.connected_to is None


def test_invited_user_with_unverified_email_is_refused(request_):
    User.objects.create(email="staff@school.test")
    claims = {"email": "staff@school.test", "email_verified": False, "hd": "school.test"}
    login = FakeSocialLogin("staff@school.test", claims=claims)

    with pytest.raises(ImmediateHttpResponse) as caught:
        WorkspaceAdapter().pre_social_login(request_, login)

    assert caught.value.response.status_code == 403
    assert login.connected_to is None


def test_returning_user_whose_claims_are_now_off_domain_is_refused(request_):
    User.objects.create(email="staff@school.test")
    claims = {"email": "staff@example.test", "email_verified": True, "hd": "example.test"}
    login = FakeSocialLogin("staff@school.test", is_existing=True, claims=claims)

    with pytest.raises(ImmediateHttpResponse) as caught:
        WorkspaceAdapter().pre_social_login(request_, login)

    assert caught.value.response.status_code == 403
    assert login.connected_to is None


def test_nobody_can_sign_themselves_up(request_):
    assert WorkspaceAdapter().is_open_for_signup(request_, FakeSocialLogin("x@school.test")) is False
    assert AccountAdapter().is_open_for_signup(request_) is False
