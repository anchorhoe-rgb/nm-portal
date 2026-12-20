from pathlib import Path

from django.apps import apps
from django.conf import settings


def test_the_documents_app_is_installed():
    assert apps.is_installed("documents")


def test_uploads_are_limited_to_twenty_megabytes():
    assert settings.MAX_UPLOAD_BYTES == 20 * 1024 * 1024


def test_libreoffice_is_found_by_a_setting():
    assert isinstance(settings.SOFFICE_BINARY, str) and settings.SOFFICE_BINARY


def test_tests_never_write_into_the_private_folder():
    assert "private" not in Path(settings.MEDIA_ROOT).parts
