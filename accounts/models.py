from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """A person allowed to sign in. The row itself is the invitation:
    sign-in is refused for any address that has no active user."""

    class Role(models.TextChoices):
        STAFF = "staff", "Staff"
        TRANSLATOR = "translator", "Translator"

    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STAFF)
    is_administrator = models.BooleanField(
        default=False,
        help_text="Can manage users, schools, checklists and templates in the admin.",
    )

    @property
    def is_translator(self):
        return self.role == self.Role.TRANSLATOR

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        self.username = self.email
        # Django's own flags follow the administrator flag, so there is
        # one switch to think about, not three.
        self.is_staff = self.is_administrator
        self.is_superuser = self.is_administrator
        super().save(*args, **kwargs)

    def __str__(self):
        return self.email
