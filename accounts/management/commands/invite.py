from django.core.management.base import BaseCommand

from accounts.models import User


class Command(BaseCommand):
    help = "Invite a person to sign in, or update an existing invitation."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument(
            "--role",
            choices=[choice for choice, _ in User.Role.choices],
            default=User.Role.STAFF,
        )
        parser.add_argument("--administrator", action="store_true")

    def handle(self, *args, email, role, administrator, **options):
        email = email.strip().lower()
        user = User.objects.filter(email=email).first()
        created = user is None
        if created:
            user = User(email=email)
            user.set_unusable_password()
        user.role = role
        if administrator:
            # Only ever grants. Removing the flag is done in the admin.
            user.is_administrator = True
        user.is_active = True
        user.save()
        verb = "Invited" if created else "Updated"
        self.stdout.write(f"{verb} one user as {role}.")
