from django.conf import settings


def test_secret_key_is_not_hardcoded_for_production():
    assert "django-insecure" not in settings.SECRET_KEY


def test_database_is_configured():
    assert settings.DATABASES["default"]["ENGINE"]


def test_workspace_domain_setting_exists():
    assert isinstance(settings.WORKSPACE_DOMAIN, str)
