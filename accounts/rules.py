"""Who may sign in. Two locks: the address must be on the school's
Workspace domain, and it must belong to an active, invited user."""

from .models import User


def find_allowed_user(email, allowed_domain):
    """Return the invited user for this address, or None if sign-in is refused."""
    email = (email or "").strip().lower()
    local, _, domain = email.rpartition("@")
    if not local or domain != allowed_domain.strip().lower():
        return None
    return User.objects.filter(email=email, is_active=True).first()


def is_workspace_account(claims, allowed_domain):
    """True only when Google itself says this is a verified account hosted
    on the school's Workspace domain. `claims` is what Google returned for
    the person; the address alone is not trusted."""
    if not isinstance(claims, dict):
        return False
    domain = (allowed_domain or "").strip().lower()
    if not domain:
        return False
    hosted = claims.get("hd")
    if not isinstance(hosted, str) or hosted.strip().lower() != domain:
        return False
    # `verified_email` is the older name; it counts only when Google did
    # not send `email_verified` at all.
    if "email_verified" in claims:
        verified = claims["email_verified"]
    else:
        verified = claims.get("verified_email")
    if verified is not True:
        return False
    email = claims.get("email")
    if not isinstance(email, str):
        return False
    local, _, email_domain = email.strip().lower().rpartition("@")
    return bool(local) and email_domain == domain
