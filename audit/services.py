from .models import AuditLog


def record(user, action, target="", detail="", **links):
    """Write one audit row. `links` carries optional foreign keys such as student=..."""
    return AuditLog.objects.create(
        user=user,
        user_email=user.email,
        action=action,
        target=target,
        detail=detail,
        **links,
    )
