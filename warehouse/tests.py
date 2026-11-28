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


def _seed_demo_for_tests():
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
        _seed_demo_for_tests()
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
            self.assertEqual(
                set(b2["pallet"].keys()),
                {"id", "pallet_number", "product_name", "quantity"},
            )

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


class LoadPalletApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        _seed_demo_for_tests()
        self.admin = User.objects.get(username="demo_admin")
        self.auditor = User.objects.get(username="demo_auditor")
        self.tech = User.objects.get(username="demo_technician")

    def _auth_as(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def _payload(self, **overrides):
        base = {
            "pallet_number": "PLT-2001",
            "barcode": "BC-2001",
            "product_name": "Copper Coils",
            "quantity": 25,
            "destination": "B1",
        }
        base.update(overrides)
        return base

    def test_load_success_creates_pallet_and_movement(self):
        self._auth_as(self.tech)
        before_pallets = Pallet.objects.count()
        before_moves = StockMovement.objects.count()

        resp = self.client.post(
            "/api/pallets/load/",
            self._payload(
                pallet_number="  PLT-2001  ",
                barcode=" BC-2001 ",
                product_name=" Copper Coils ",
                destination=" B1 ",
            ),
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        data = resp.json()
        self.assertEqual(data["pallet_number"], "PLT-2001")
        self.assertEqual(data["barcode"], "BC-2001")
        self.assertEqual(data["product_name"], "Copper Coils")
        self.assertEqual(data["quantity"], 25)
        self.assertEqual(data["status"], Pallet.Status.IN_STOCK)
        self.assertEqual(data["location"], "B1")
        self.assertEqual(data["loaded_by"], "demo_technician")
        self.assertIsNone(data["unloaded_at"])
        self.assertIsNone(data["unloaded_by"])

        self.assertEqual(Pallet.objects.count(), before_pallets + 1)
        self.assertEqual(StockMovement.objects.count(), before_moves + 1)
        move = StockMovement.objects.get(pallet_id=data["id"])
        self.assertEqual(move.action, StockMovement.Action.LOAD)
        self.assertEqual(move.from_location.code, "A1")
        self.assertEqual(move.to_location.code, "B1")
        self.assertEqual(move.performed_by, self.tech)

        # Matches GET /api/pallets/{id}/
        detail = self.client.get(f"/api/pallets/{data['id']}/")
        self.assertEqual(detail.json(), data)

    def test_load_permissions_401_and_403(self):
        self.client.credentials()
        unauth = self.client.post("/api/pallets/load/", self._payload(), format="json")
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        self._auth_as(self.auditor)
        forbidden = self.client.post("/api/pallets/load/", self._payload(), format="json")
        self.assertEqual(forbidden.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(set(forbidden.json().keys()), {"code", "message", "fields"})

    def test_load_rejects_transfer_point_and_unknown_location(self):
        self._auth_as(self.tech)

        a1_resp = self.client.post(
            "/api/pallets/load/", self._payload(destination="A1"), format="json"
        )
        self.assertEqual(a1_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(a1_resp.json()["code"], "transfer_point_not_allowed")

        unknown_resp = self.client.post(
            "/api/pallets/load/", self._payload(destination="Z9"), format="json"
        )
        self.assertEqual(unknown_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(unknown_resp.json()["code"], "unknown_location")

    def test_load_rejects_occupied_and_duplicate_in_stock_with_409(self):
        self._auth_as(self.tech)

        # B2 is already occupied by seeded PLT-1001
        occ = self.client.post(
            "/api/pallets/load/", self._payload(destination="B2"), format="json"
        )
        self.assertEqual(occ.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(occ.json()["code"], "location_occupied")

        dup_num = self.client.post(
            "/api/pallets/load/",
            self._payload(pallet_number="PLT-1001", destination="B1"),
            format="json",
        )
        self.assertEqual(dup_num.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(dup_num.json()["code"], "duplicate_pallet_number")

        dup_bc = self.client.post(
            "/api/pallets/load/",
            self._payload(barcode="BC-1001", destination="B1"),
            format="json",
        )
        self.assertEqual(dup_bc.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(dup_bc.json()["code"], "duplicate_barcode")

    def test_load_validation_rejects_invalid_inputs_with_400(self):
        self._auth_as(self.tech)
        invalid_cases = [
            ("pallet_number", "   "),
            ("pallet_number", "AB"),
            ("pallet_number", "P" * 31),
            ("barcode", "  "),
            ("barcode", "12"),
            ("barcode", "B" * 65),
            ("product_name", "   "),
            ("product_name", "X" * 101),
            ("destination", "  "),
            ("quantity", 0),
            ("quantity", -3),
            ("quantity", 10001),
            ("quantity", 2.5),
            ("quantity", "10"),
            ("quantity", True),
            ("quantity", False),
        ]
        for field_name, bad_value in invalid_cases:
            with self.subTest(field=field_name, value=bad_value):
                resp = self.client.post(
                    "/api/pallets/load/",
                    self._payload(**{field_name: bad_value}),
                    format="json",
                )
                self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
                body = resp.json()
                self.assertEqual(body["code"], "validation_error")
                self.assertIn(field_name, body["fields"])

    def test_load_allows_reusing_unloaded_pallet_number_and_is_case_sensitive(self):
        pallet = Pallet.objects.get(pallet_number="PLT-1001")
        pallet.status = Pallet.Status.UNLOADED
        pallet.location = None
        pallet.unloaded_at = timezone.now()
        pallet.unloaded_by = self.tech
        pallet.save()

        self._auth_as(self.admin)
        reused = self.client.post(
            "/api/pallets/load/",
            self._payload(
                pallet_number="PLT-1001",
                barcode="BC-1001",
                destination="B1",
            ),
            format="json",
        )
        self.assertEqual(reused.status_code, status.HTTP_201_CREATED)

        # Case-sensitive: plt-1001 is distinct from PLT-1001
        lowercase = self.client.post(
            "/api/pallets/load/",
            self._payload(
                pallet_number="plt-1001",
                barcode="bc-1001",
                destination="B2",
            ),
            format="json",
        )
        self.assertEqual(lowercase.status_code, status.HTTP_201_CREATED)
        self.assertEqual(lowercase.json()["pallet_number"], "plt-1001")

    def test_race_bypassing_fast_path_hits_db_constraint_and_returns_clean_409(self):
        self._auth_as(self.tech)
        before_pallets = Pallet.objects.count()

        with patch("warehouse.services._check_load_fast_path", return_value=None):
            resp = self.client.post(
                "/api/pallets/load/",
                self._payload(destination="B2"),
                format="json",
            )

        self.assertEqual(resp.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(resp.json()["code"], "location_occupied")
        self.assertEqual(Pallet.objects.count(), before_pallets)

    def test_atomicity_rolls_back_pallet_if_movement_creation_fails(self):
        self._auth_as(self.tech)
        before_pallets = Pallet.objects.count()
        before_moves = StockMovement.objects.count()

        with patch(
            "warehouse.services.StockMovement.objects.create",
            side_effect=RuntimeError("simulated crash"),
        ):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    "/api/pallets/load/",
                    self._payload(destination="B1"),
                    format="json",
                )

        self.assertEqual(Pallet.objects.count(), before_pallets)
        self.assertEqual(StockMovement.objects.count(), before_moves)


class UnloadPalletApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        _seed_demo_for_tests()
        self.admin = User.objects.get(username="demo_admin")
        self.auditor = User.objects.get(username="demo_auditor")
        self.tech = User.objects.get(username="demo_technician")
        self.pallet = Pallet.objects.get(pallet_number="PLT-1001")

    def _auth_as(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def test_unload_success_updates_pallet_writes_movement_and_frees_location(self):
        self._auth_as(self.tech)
        before_moves = StockMovement.objects.count()

        resp = self.client.post(
            f"/api/pallets/{self.pallet.id}/unload/",
            {"location": "B2"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.json()
        self.assertEqual(data["status"], Pallet.Status.UNLOADED)
        self.assertIsNone(data["location"])
        self.assertIsNotNone(data["unloaded_at"])
        self.assertEqual(data["unloaded_by"], "demo_technician")

        self.assertEqual(StockMovement.objects.count(), before_moves + 1)
        move = StockMovement.objects.order_by("-id").first()
        self.assertEqual(move.action, StockMovement.Action.UNLOAD)
        self.assertEqual(move.from_location.code, "B2")
        self.assertEqual(move.to_location.code, "A1")
        self.assertEqual(move.performed_by, self.tech)

        locations = self.client.get("/api/locations/").json()
        b2 = next(cell for cell in locations if cell["code"] == "B2")
        self.assertFalse(b2["occupied"])
        self.assertIsNone(b2["pallet"])

        # Same location can be loaded again after unloading
        reload_resp = self.client.post(
            "/api/pallets/load/",
            {
                "pallet_number": "PLT-NEW",
                "barcode": "BC-NEW",
                "product_name": "Replacement Item",
                "quantity": 10,
                "destination": "B2",
            },
            format="json",
        )
        self.assertEqual(reload_resp.status_code, status.HTTP_201_CREATED)

    def test_unload_permissions_401_403_and_invalid_inputs_400_404(self):
        self.client.credentials()
        unauth = self.client.post(
            f"/api/pallets/{self.pallet.id}/unload/", {"location": "B2"}, format="json"
        )
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        self._auth_as(self.auditor)
        forbidden = self.client.post(
            f"/api/pallets/{self.pallet.id}/unload/", {"location": "B2"}, format="json"
        )
        self.assertEqual(forbidden.status_code, status.HTTP_403_FORBIDDEN)

        self._auth_as(self.tech)
        a1_resp = self.client.post(
            f"/api/pallets/{self.pallet.id}/unload/", {"location": "A1"}, format="json"
        )
        self.assertEqual(a1_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(a1_resp.json()["code"], "transfer_point_not_allowed")

        unknown_loc = self.client.post(
            f"/api/pallets/{self.pallet.id}/unload/", {"location": "Z9"}, format="json"
        )
        self.assertEqual(unknown_loc.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(unknown_loc.json()["code"], "unknown_location")

        missing_pallet = self.client.post(
            "/api/pallets/999999/unload/", {"location": "B2"}, format="json"
        )
        self.assertEqual(missing_pallet.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(missing_pallet.json()["code"], "not_found")

    def test_unload_twice_returns_409_already_unloaded(self):
        self._auth_as(self.tech)
        first = self.client.post(
            f"/api/pallets/{self.pallet.id}/unload/", {"location": "B2"}, format="json"
        )
        self.assertEqual(first.status_code, status.HTTP_200_OK)

        second = self.client.post(
            f"/api/pallets/{self.pallet.id}/unload/", {"location": "B2"}, format="json"
        )
        self.assertEqual(second.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(second.json()["code"], "already_unloaded")

    def test_unload_stale_location_returns_409_and_keeps_pallet_in_stock(self):
        self._auth_as(self.tech)
        before_moves = StockMovement.objects.count()

        # self.pallet is at B2, stale request claims C1 (free)
        resp = self.client.post(
            f"/api/pallets/{self.pallet.id}/unload/", {"location": "C1"}, format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(resp.json()["code"], "pallet_not_at_location")

        self.pallet.refresh_from_db()
        self.assertEqual(self.pallet.status, Pallet.Status.IN_STOCK)
        self.assertEqual(self.pallet.location.code, "B2")
        self.assertEqual(StockMovement.objects.count(), before_moves)

    def test_unload_when_location_holds_different_pallet_returns_409(self):
        self._auth_as(self.tech)
        self.client.post(
            f"/api/pallets/{self.pallet.id}/unload/", {"location": "B2"}, format="json"
        )
        replacement = self.client.post(
            "/api/pallets/load/",
            {
                "pallet_number": "PLT-REPLACE",
                "barcode": "BC-REPLACE",
                "product_name": "New Crate",
                "quantity": 15,
                "destination": "B2",
            },
            format="json",
        ).json()

        before_moves = StockMovement.objects.count()
        stale = self.client.post(
            f"/api/pallets/{self.pallet.id}/unload/", {"location": "B2"}, format="json"
        )
        self.assertEqual(stale.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(stale.json()["code"], "location_holds_other_pallet")

        replacement_obj = Pallet.objects.get(id=replacement["id"])
        self.assertEqual(replacement_obj.status, Pallet.Status.IN_STOCK)
        self.assertEqual(replacement_obj.location.code, "B2")
        self.assertEqual(StockMovement.objects.count(), before_moves)
