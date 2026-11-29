import os
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from warehouse.models import DailyOccupancy, Location, Pallet, Shuttle, StockMovement

User = get_user_model()

DEMO_USER_SPECS = (
    ("EVAL_ADMIN_USERNAME", "EVAL_ADMIN_PASSWORD", User.Role.ADMIN),
    ("EVAL_AUDITOR_USERNAME", "EVAL_AUDITOR_PASSWORD", User.Role.AUDITOR),
    ("EVAL_TECHNICIAN_USERNAME", "EVAL_TECHNICIAN_PASSWORD", User.Role.TECHNICIAN),
)

GRID_COLUMNS = ("A", "B", "C", "D", "E")
GRID_ROWS = (1, 2, 3, 4, 5)

SAMPLE_PALLETS = (
    ("PLT-1001", "BC-1001", "Motor Bearings", 24, "B2"),
    ("PLT-1002", "BC-1002", "Hydraulic Valves", 12, "C3"),
    ("PLT-1003", "BC-1003", "Sensor Modules", 40, "D1"),
    ("PLT-1004", "BC-1004", "Steel Fasteners", 150, "E4"),
    ("PLT-1005", "BC-1005", "Control Harnesses", 18, "A3"),
)

# Deterministic occupied counts for 6 days before today, ending close to 5 sample pallets.
SAMPLE_HISTORY_OCCUPIED = (2, 4, 3, 6, 5, 4)


class Command(BaseCommand):
    help = "Idempotently seed demo accounts, locations, shuttle, history, and initial pallets."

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
            seeded_users: dict[str, User] = {}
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
                seeded_users[role] = user
                action = "Created" if created else "Updated"
                self.stdout.write(f"{action} demo user '{username}' ({role}).")

            locations_by_code: dict[str, Location] = {}
            for row in GRID_ROWS:
                for col in GRID_COLUMNS:
                    code = f"{col}{row}"
                    loc, _ = Location.objects.update_or_create(
                        code=code,
                        defaults={
                            "column": col,
                            "row": row,
                            "is_transfer_point": (code == "A1"),
                        },
                    )
                    locations_by_code[code] = loc

            self.stdout.write(f"Ensured {len(locations_by_code)} warehouse locations.")

            if not Pallet.objects.exists():
                technician = seeded_users[User.Role.TECHNICIAN]
                transfer_point = locations_by_code["A1"]
                for (
                    pallet_number,
                    barcode,
                    product_name,
                    quantity,
                    dest_code,
                ) in SAMPLE_PALLETS:
                    dest = locations_by_code[dest_code]
                    pallet = Pallet.objects.create(
                        pallet_number=pallet_number,
                        barcode=barcode,
                        product_name=product_name,
                        quantity=quantity,
                        status=Pallet.Status.IN_STOCK,
                        location=dest,
                        loaded_by=technician,
                    )
                    StockMovement.objects.create(
                        pallet=pallet,
                        action=StockMovement.Action.LOAD,
                        from_location=transfer_point,
                        to_location=dest,
                        performed_by=technician,
                    )
                self.stdout.write(f"Seeded {len(SAMPLE_PALLETS)} sample pallets.")

            Shuttle.objects.update_or_create(
                identifier="SHUTTLE-01",
                defaults={
                    "status": Shuttle.Status.IDLE,
                    "battery_percent": 87,
                },
            )
            self.stdout.write("Ensured shuttle SHUTTLE-01.")

            capacity = Location.objects.filter(is_transfer_point=False).count()
            today = timezone.localdate()
            for days_ago, occupied in zip(
                range(6, 0, -1), SAMPLE_HISTORY_OCCUPIED, strict=True
            ):
                snapshot_date = today - timedelta(days=days_ago)
                DailyOccupancy.objects.update_or_create(
                    date=snapshot_date,
                    defaults={
                        "occupied": min(occupied, capacity),
                        "capacity": capacity,
                    },
                )
            self.stdout.write("Ensured 6-day historical occupancy snapshots.")
