import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

User = get_user_model()

DEMO_USER_SPECS = (
    ("EVAL_ADMIN_USERNAME", "EVAL_ADMIN_PASSWORD", User.Role.ADMIN),
    ("EVAL_AUDITOR_USERNAME", "EVAL_AUDITOR_PASSWORD", User.Role.AUDITOR),
    ("EVAL_TECHNICIAN_USERNAME", "EVAL_TECHNICIAN_PASSWORD", User.Role.TECHNICIAN),
)


class Command(BaseCommand):
    help = "Idempotently seed demo accounts (and later warehouse baseline data)."

    def handle(self, *args, **options):
        credentials: list[tuple[str, str, str]] = []
        for username_var, password_var, role in DEMO_USER_SPECS:
            username = os.environ.get(username_var, "").strip()
            if not username:
                raise CommandError(
                    f"Missing or empty required environment variable: {username_var}"
                )

            password = os.environ.get(password_var, "")
            if not password or not password.strip():
                raise CommandError(
                    f"Missing or empty required environment variable: {password_var}"
                )

            credentials.append((username, password, role))

        with transaction.atomic():
            for username, password, role in credentials:
                user, created = User.objects.update_or_create(
                    username=username,
                    defaults={
                        "role": role,
                        "is_active": True,
                    },
                )
                user.set_password(password)
                user.save(update_fields=["password"])
                action = "Created" if created else "Updated"
                self.stdout.write(f"{action} demo user '{username}' ({role}).")

        # TODO: Later tickets will add idempotent seeding for:
        # - 25 warehouse Location rows (A1 flagged is_transfer_point=True)
        # - 1 Shuttle row
        # - 6 prior DailyOccupancy sample history rows
        # - Sample IN_STOCK Pallet rows (only when Pallet table has 0 rows)
