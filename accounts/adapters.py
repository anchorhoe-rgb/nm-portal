from allauth.account.adapter import DefaultAccountAdapter
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.conf import settings
from django.shortcuts import render

from .rules import find_allowed_user, is_workspace_account


class AccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request):
        return False


class WorkspaceAdapter(DefaultSocialAccountAdapter):
    """Apply the sign-in rule after Google has identified the person
    and before a session is created."""

    def is_open_for_signup(self, request, sociallogin):
        return False

    def pre_social_login(self, request, sociallogin):
        # Google's own claims come first: allauth refreshes them on every
        # login, so a returning person is checked again each time.
        claims = getattr(sociallogin.account, "extra_data", None)
        user = None
        if is_workspace_account(claims, settings.WORKSPACE_DOMAIN):
            user = find_allowed_user(sociallogin.user.email, settings.WORKSPACE_DOMAIN)
        if user is None:
            response = render(request, "accounts/refused.html", status=403)
            raise ImmediateHttpResponse(response)
        if not sociallogin.is_existing:
            sociallogin.connect(request, user)
