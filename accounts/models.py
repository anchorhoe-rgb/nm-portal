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
    printed_name = models.CharField(
        max_length=200,
        blank=True,
        help_text="A translator's name as printed on translations. Needed before they can approve.",
    )
    printed_name_kana = models.CharField(
        "Printed name (katakana)",
        max_length=200,
        blank=True,
        help_text="The same name in katakana, for translations that print both.",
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
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            # A partial save still has to write what was derived above.
            update_fields = set(update_fields)
            if "is_administrator" in update_fields:
                update_fields |= {"is_staff", "is_superuser"}
            if "email" in update_fields:
                update_fields.add("username")
            kwargs["update_fields"] = update_fields
        super().save(*args, **kwargs)

    def __str__(self):
        return self.email
