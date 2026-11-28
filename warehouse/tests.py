import os
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from warehouse.models import Location, Pallet, StockMovement

User = get_user_model()


class HealthEndpointTests(TestCase):
    def test_health_returns_200_without_authentication(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)

    def test_health_response_body_is_ok(self):
        response = self.client.get("/health/")
        self.assertEqual(response.json(), {"status": "ok"})


class PalletModelConstraintTests(TestCase):
    def setUp(self):
        self.tech = User.objects.create_user(
            username="model_tech",
            password="test-password-123",
            role=User.Role.TECHNICIAN,
        )
        self.b2 = Location.objects.create(
            code="B2", column="B", row=2, is_transfer_point=False
        )
        self.c3 = Location.objects.create(
            code="C3", column="C", row=3, is_transfer_point=False
        )

    def test_second_in_stock_pallet_in_same_location_raises_integrity_error(self):
        Pallet.objects.create(
            pallet_number="PLT-1",
            barcode="BC-1",
            product_name="Item A",
            quantity=5,
            status=Pallet.Status.IN_STOCK,
            location=self.b2,
            loaded_by=self.tech,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Pallet.objects.create(
                    pallet_number="PLT-2",
                    barcode="BC-2",
                    product_name="Item B",
                    quantity=3,
                    status=Pallet.Status.IN_STOCK,
                    location=self.b2,
                    loaded_by=self.tech,
                )

    def test_duplicate_in_stock_pallet_number_and_barcode_rejected(self):
        Pallet.objects.create(
            pallet_number="PLT-DUP",
            barcode="BC-DUP",
            product_name="Item A",
            quantity=5,
            status=Pallet.Status.IN_STOCK,
            location=self.b2,
            loaded_by=self.tech,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Pallet.objects.create(
                    pallet_number="PLT-DUP",
                    barcode="BC-OTHER",
                    product_name="Item B",
                    quantity=2,
                    status=Pallet.Status.IN_STOCK,
                    location=self.c3,
                    loaded_by=self.tech,
                )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Pallet.objects.create(
                    pallet_number="PLT-OTHER",
                    barcode="BC-DUP",
                    product_name="Item C",
                    quantity=2,
                    status=Pallet.Status.IN_STOCK,
                    location=self.c3,
                    loaded_by=self.tech,
                )

    def test_unloaded_pallet_allows_reusing_number_barcode_and_location(self):
        first = Pallet.objects.create(
            pallet_number="PLT-REUSE",
            barcode="BC-REUSE",
            product_name="Item A",
            quantity=10,
            status=Pallet.Status.IN_STOCK,
            location=self.b2,
            loaded_by=self.tech,
        )
        first.status = Pallet.Status.UNLOADED
        first.location = None
        first.unloaded_at = timezone.now()
        first.unloaded_by = self.tech
        first.save()

        second = Pallet.objects.create(
            pallet_number="PLT-REUSE",
            barcode="BC-REUSE",
            product_name="Item A",
            quantity=8,
            status=Pallet.Status.IN_STOCK,
            location=self.b2,
            loaded_by=self.tech,
        )
        self.assertEqual(second.location, self.b2)
        self.assertEqual(Pallet.objects.count(), 2)

    def test_status_must_match_location_nullability(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Pallet.objects.create(
                    pallet_number="PLT-NOLOC",
                    barcode="BC-NOLOC",
                    product_name="Item A",
                    quantity=1,
                    status=Pallet.Status.IN_STOCK,
                    location=None,
                    loaded_by=self.tech,
                )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Pallet.objects.create(
                    pallet_number="PLT-HASLOC",
                    barcode="BC-HASLOC",
                    product_name="Item A",
                    quantity=1,
                    status=Pallet.Status.UNLOADED,
                    location=self.b2,
                    loaded_by=self.tech,
                )

    def test_quantity_zero_rejected_by_check_constraint(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Pallet.objects.create(
                    pallet_number="PLT-ZERO",
                    barcode="BC-ZERO",
                    product_name="Item A",
                    quantity=0,
                    status=Pallet.Status.IN_STOCK,
                    location=self.b2,
                    loaded_by=self.tech,
                )


class SeedDemoTests(TestCase):
    def _eval_env(self):
        return {
            "EVAL_ADMIN_USERNAME": "demo_admin",
            "EVAL_ADMIN_PASSWORD": "AdminPass-123456",
            "EVAL_AUDITOR_USERNAME": "demo_auditor",
            "EVAL_AUDITOR_PASSWORD": "AuditorPass-123456",
            "EVAL_TECHNICIAN_USERNAME": "demo_technician",
            "EVAL_TECHNICIAN_PASSWORD": "TechPass-123456",
        }

    def test_seed_demo_creates_users_25_locations_and_sample_pallets_idempotently(self):
        env = self._eval_env()
        out = StringIO()

        with patch.dict(os.environ, env, clear=True):
            call_command("seed_demo", stdout=out)
            self.assertEqual(User.objects.count(), 3)
            self.assertEqual(Location.objects.count(), 25)
            self.assertEqual(
                list(
                    Location.objects.filter(is_transfer_point=True).values_list(
                        "code", flat=True
                    )
                ),
                ["A1"],
            )
            self.assertEqual(Pallet.objects.count(), 5)
            self.assertEqual(StockMovement.objects.count(), 5)

            admin = User.objects.get(username="demo_admin")
            tech = User.objects.get(username="demo_technician")
            self.assertFalse(admin.is_superuser)
            self.assertTrue(admin.check_password(env["EVAL_ADMIN_PASSWORD"]))
            self.assertNotIn(env["EVAL_ADMIN_PASSWORD"], out.getvalue())
            self.assertTrue(
                all(p.loaded_by_id == tech.id for p in Pallet.objects.all())
            )
            self.assertTrue(
                all(
                    m.action == StockMovement.Action.LOAD
                    and m.from_location.code == "A1"
                    for m in StockMovement.objects.all()
                )
            )

            # Second run: still 3 users, 25 locations, 5 pallets, 5 movements
            call_command("seed_demo", stdout=out)
            self.assertEqual(User.objects.count(), 3)
            self.assertEqual(Location.objects.count(), 25)
            self.assertEqual(Pallet.objects.count(), 5)
            self.assertEqual(StockMovement.objects.count(), 5)

    def test_seed_demo_skips_sample_pallets_when_only_unloaded_pallet_exists(self):
        env = self._eval_env()
        tech = User.objects.create_user(
            username="demo_technician",
            password=env["EVAL_TECHNICIAN_PASSWORD"],
            role=User.Role.TECHNICIAN,
        )
        Pallet.objects.create(
            pallet_number="PLT-OLD",
            barcode="BC-OLD",
            product_name="Old Item",
            quantity=4,
            status=Pallet.Status.UNLOADED,
            location=None,
            loaded_by=tech,
            unloaded_at=timezone.now(),
            unloaded_by=tech,
        )

        with patch.dict(os.environ, env, clear=True):
            call_command("seed_demo", stdout=StringIO())

        self.assertEqual(Location.objects.count(), 25)
        self.assertEqual(Pallet.objects.count(), 1)
        self.assertEqual(Pallet.objects.filter(status=Pallet.Status.IN_STOCK).count(), 0)

    def test_seed_demo_missing_var_fails_and_creates_nothing(self):
        env = self._eval_env()
        del env["EVAL_AUDITOR_PASSWORD"]

        with patch.dict(os.environ, env, clear=True):
            with self.assertRaisesMessage(CommandError, "EVAL_AUDITOR_PASSWORD"):
                call_command("seed_demo")

        self.assertEqual(User.objects.count(), 0)
        self.assertEqual(Location.objects.count(), 0)


class WarehouseReadApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        env = {
            "EVAL_ADMIN_USERNAME": "demo_admin",
            "EVAL_ADMIN_PASSWORD": "AdminPass-123456",
            "EVAL_AUDITOR_USERNAME": "demo_auditor",
            "EVAL_AUDITOR_PASSWORD": "AuditorPass-123456",
            "EVAL_TECHNICIAN_USERNAME": "demo_technician",
            "EVAL_TECHNICIAN_PASSWORD": "TechPass-123456",
        }
        with patch.dict(os.environ, env, clear=True):
            call_command("seed_demo", stdout=StringIO())

        self.admin = User.objects.get(username="demo_admin")
        self.auditor = User.objects.get(username="demo_auditor")
        self.tech = User.objects.get(username="demo_technician")

    def _auth_as(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def test_unauthenticated_requests_return_401_standard_error(self):
        self.client.credentials()
        for url in ("/api/locations/", "/api/pallets/1/"):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)
            self.assertEqual(set(resp.json().keys()), {"code", "message", "fields"})

    def test_locations_accessible_to_all_roles_and_avoids_n_plus_one(self):
        for user in (self.admin, self.auditor, self.tech):
            self._auth_as(user)
            # 1 query for Token+User auth, 1 for Location list, 1 for IN_STOCK Pallets
            with self.assertNumQueries(3):
                resp = self.client.get("/api/locations/")
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            data = resp.json()
            self.assertEqual(len(data), 25)
            self.assertEqual(
                [cell["code"] for cell in data[:6]],
                ["A1", "B1", "C1", "D1", "E1", "A2"],
            )

            a1 = data[0]
            self.assertTrue(a1["is_transfer_point"])
            self.assertFalse(a1["occupied"])
            self.assertIsNone(a1["pallet"])

            b2 = next(cell for cell in data if cell["code"] == "B2")
            self.assertFalse(b2["is_transfer_point"])
            self.assertTrue(b2["occupied"])
            self.assertEqual(b2["pallet"]["pallet_number"], "PLT-1001")
            self.assertEqual(set(b2["pallet"].keys()), {"id", "pallet_number", "product_name", "quantity"})

    def test_unloaded_pallet_does_not_mark_location_occupied(self):
        pallet = Pallet.objects.get(pallet_number="PLT-1001")
        pallet.status = Pallet.Status.UNLOADED
        pallet.location = None
        pallet.unloaded_at = timezone.now()
        pallet.unloaded_by = self.tech
        pallet.save()

        self._auth_as(self.auditor)
        resp = self.client.get("/api/locations/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        b2 = next(cell for cell in resp.json() if cell["code"] == "B2")
        self.assertFalse(b2["occupied"])
        self.assertIsNone(b2["pallet"])

    def test_pallet_detail_and_404_standard_error(self):
        pallet = Pallet.objects.get(pallet_number="PLT-1001")
        self._auth_as(self.auditor)

        resp = self.client.get(f"/api/pallets/{pallet.id}/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.json()
        self.assertEqual(data["pallet_number"], "PLT-1001")
        self.assertEqual(data["location"], "B2")
        self.assertEqual(data["loaded_by"], "demo_technician")
        self.assertIsNotNone(data["loaded_at"])

        missing = self.client.get("/api/pallets/999999/")
        self.assertEqual(missing.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            missing.json(),
            {"code": "not_found", "message": "Pallet not found.", "fields": {}},
        )
