import pytest


@pytest.fixture(autouse=True)
def media_in_a_temporary_folder(settings, tmp_path):
    """Tests never write uploads or generated files under private/."""
    settings.MEDIA_ROOT = tmp_path / "media"
