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
