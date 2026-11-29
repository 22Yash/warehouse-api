from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.urls import path
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.test import APIClient
from rest_framework.views import APIView

from accounts.permissions import IsAdminRole, IsAuditorOrAdmin, IsTechnicianOrAdmin

User = get_user_model()


class _TechOrAdminTestView(APIView):
    permission_classes = [IsTechnicianOrAdmin]

    def get(self, request):
        return Response({"ok": True})


class _AuditorOrAdminTestView(APIView):
    permission_classes = [IsAuditorOrAdmin]

    def get(self, request):
        return Response({"ok": True})


class _AdminOnlyTestView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        return Response({"ok": True})


urlpatterns = [
    path("test-perm/tech/", _TechOrAdminTestView.as_view()),
    path("test-perm/auditor/", _AuditorOrAdminTestView.as_view()),
    path("test-perm/admin/", _AdminOnlyTestView.as_view()),
]


class UserModelTests(TestCase):
    def test_role_choices_and_default(self):
        user = User.objects.create_user(
            username="default_user",
            password="test-password-123",
        )
        self.assertEqual(user.role, User.Role.AUDITOR)
        self.assertEqual(
            set(User.Role.values),
            {"ADMIN", "AUDITOR", "TECHNICIAN"},
        )

    def test_invalid_role_rejected_by_validation_and_db_constraint(self):
        user = User(username="bad_role_user", role="SUPER_GURU")
        user.set_password("test-password-123")
        with self.assertRaises(ValidationError):
            user.full_clean()

        with self.assertRaises(IntegrityError):
            user.save()


class AuthEndpointTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.password = "valid-pass-12345"
        self.user = User.objects.create_user(
            username="tech1",
            password=self.password,
            role=User.Role.TECHNICIAN,
        )
        self.inactive_user = User.objects.create_user(
            username="inactive1",
            password=self.password,
            role=User.Role.AUDITOR,
            is_active=False,
        )

    def test_login_success_returns_token_and_user_summary(self):
        response = self.client.post(
            "/api/auth/login/",
            {"username": "tech1", "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertIn("token", data)
        self.assertEqual(
            data["user"],
            {"username": "tech1", "role": "TECHNICIAN"},
        )

    def test_login_failures_return_identical_generic_401(self):
        expected = {
            "code": "invalid_credentials",
            "message": "Invalid username or password",
            "fields": {},
        }

        wrong_pw = self.client.post(
            "/api/auth/login/",
            {"username": "tech1", "password": "wrong-password-123"},
            format="json",
        )
        unknown = self.client.post(
            "/api/auth/login/",
            {"username": "nobody", "password": self.password},
            format="json",
        )
        inactive = self.client.post(
            "/api/auth/login/",
            {"username": "inactive1", "password": self.password},
            format="json",
        )

        for resp in (wrong_pw, unknown, inactive):
            self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)
            self.assertEqual(resp.json(), expected)

    def test_me_requires_authentication_and_returns_user_info(self):
        unauth = self.client.get("/api/auth/me/")
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(set(unauth.json().keys()), {"code", "message", "fields"})

        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        me = self.client.get("/api/auth/me/")
        self.assertEqual(me.status_code, status.HTTP_200_OK)
        self.assertEqual(me.json(), {"username": "tech1", "role": "TECHNICIAN"})

    def test_logout_deletes_and_invalidates_token(self):
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        logout_resp = self.client.post("/api/auth/logout/")
        self.assertEqual(logout_resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Token.objects.filter(key=token.key).exists())

        after_resp = self.client.get("/api/auth/me/")
        self.assertEqual(after_resp.status_code, status.HTTP_401_UNAUTHORIZED)


@override_settings(ROOT_URLCONF="accounts.tests")
class PermissionClassTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username="p_admin", password="pw-1234567890", role=User.Role.ADMIN
        )
        self.auditor = User.objects.create_user(
            username="p_auditor", password="pw-1234567890", role=User.Role.AUDITOR
        )
        self.tech = User.objects.create_user(
            username="p_tech", password="pw-1234567890", role=User.Role.TECHNICIAN
        )

    def _auth_as(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def test_unauthenticated_rejected_on_all_role_permissions(self):
        self.client.credentials()
        for url in ("/test-perm/tech/", "/test-perm/auditor/", "/test-perm/admin/"):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_role_matrix_enforced(self):
        matrix = [
            (self.tech, 200, 403, 403),
            (self.auditor, 403, 200, 403),
            (self.admin, 200, 200, 200),
        ]
        for user, exp_tech, exp_aud, exp_admin in matrix:
            self._auth_as(user)
            self.assertEqual(self.client.get("/test-perm/tech/").status_code, exp_tech)
            self.assertEqual(self.client.get("/test-perm/auditor/").status_code, exp_aud)
            self.assertEqual(self.client.get("/test-perm/admin/").status_code, exp_admin)


class UserAdminApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            username="admin_main",
            password="AdminPassword-1234",
            role=User.Role.ADMIN,
        )
        self.auditor = User.objects.create_user(
            username="auditor_one",
            password="AuditorPassword-123",
            role=User.Role.AUDITOR,
        )
        self.tech = User.objects.create_user(
            username="tech_one",
            password="TechPassword-1234",
            role=User.Role.TECHNICIAN,
        )

    def _auth_as(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        return token

    def test_non_admins_and_unauthenticated_rejected(self):
        self.client.credentials()
        self.assertEqual(self.client.get("/api/users/").status_code, 401)
        self.assertEqual(self.client.post("/api/users/", {}, format="json").status_code, 401)
        self.assertEqual(
            self.client.patch(f"/api/users/{self.tech.id}/", {}, format="json").status_code,
            401,
        )
        self.assertEqual(
            self.client.post(
                f"/api/users/{self.tech.id}/reset-password/", {}, format="json"
            ).status_code,
            401,
        )

        for non_admin in (self.tech, self.auditor):
            self._auth_as(non_admin)
            self.assertEqual(self.client.get("/api/users/").status_code, 403)
            self.assertEqual(
                self.client.post(
                    "/api/users/",
                    {
                        "username": "new_user",
                        "password": "ValidPassword123",
                        "role": "AUDITOR",
                    },
                    format="json",
                ).status_code,
                403,
            )
            self.assertEqual(
                self.client.patch(
                    f"/api/users/{self.tech.id}/",
                    {"is_active": False},
                    format="json",
                ).status_code,
                403,
            )
            self.assertEqual(
                self.client.post(
                    f"/api/users/{self.tech.id}/reset-password/",
                    {"password": "NewValidPassword123"},
                    format="json",
                ).status_code,
                403,
            )

    def test_create_and_list_users_never_exposes_passwords(self):
        self._auth_as(self.admin)

        created = self.client.post(
            "/api/users/",
            {
                "username": "  fresh_tech  ",
                "password": "FreshPassword-1234",
                "role": "TECHNICIAN",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        body = created.json()
        self.assertEqual(body["username"], "fresh_tech")
        self.assertEqual(body["role"], "TECHNICIAN")
        self.assertTrue(body["is_active"])
        self.assertNotIn("password", body)

        listed = self.client.get("/api/users/")
        self.assertEqual(listed.status_code, 200)
        for row in listed.json():
            self.assertNotIn("password", row)

        # Created user can log in
        self.client.credentials()
        login = self.client.post(
            "/api/auth/login/",
            {"username": "fresh_tech", "password": "FreshPassword-1234"},
            format="json",
        )
        self.assertEqual(login.status_code, 200)

    def test_create_and_update_validation_failures(self):
        self._auth_as(self.admin)

        bad_creates = [
            {"username": "   ", "password": "ValidPassword123", "role": "AUDITOR"},
            {"username": "tech_one", "password": "ValidPassword123", "role": "AUDITOR"},
            {"username": "u" * 151, "password": "ValidPassword123", "role": "AUDITOR"},
            {"username": "u1", "password": "short11char", "role": "AUDITOR"},
            {"username": "u2", "password": "x" * 129, "role": "AUDITOR"},
            {"username": "u3", "password": "has space 1234", "role": "AUDITOR"},
            {"username": "u4", "password": "ValidPassword123", "role": "ADMIN"},
            {"username": "u5", "password": "ValidPassword123", "role": "MANAGER"},
        ]
        for payload in bad_creates:
            resp = self.client.post("/api/users/", payload, format="json")
            self.assertEqual(resp.status_code, 400, payload)
            self.assertEqual(resp.json()["code"], "validation_error")

        bad_patch = self.client.patch(
            f"/api/users/{self.tech.id}/",
            {"role": "ADMIN"},
            format="json",
        )
        self.assertEqual(bad_patch.status_code, 400)

        bad_active = self.client.patch(
            f"/api/users/{self.tech.id}/",
            {"is_active": "false"},
            format="json",
        )
        self.assertEqual(bad_active.status_code, 400)

        self.assertEqual(
            self.client.patch(
                "/api/users/999999/", {"is_active": False}, format="json"
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                "/api/users/999999/reset-password/",
                {"password": "ValidPassword123"},
                format="json",
            ).status_code,
            404,
        )

    def test_last_active_admin_cannot_be_deactivated_or_demoted(self):
        self._auth_as(self.admin)

        deact = self.client.patch(
            f"/api/users/{self.admin.id}/",
            {"is_active": False},
            format="json",
        )
        self.assertEqual(deact.status_code, 409)
        self.assertEqual(deact.json()["code"], "last_admin_protected")

        demote = self.client.patch(
            f"/api/users/{self.admin.id}/",
            {"role": "AUDITOR"},
            format="json",
        )
        self.assertEqual(demote.status_code, 409)
        self.assertEqual(demote.json()["code"], "last_admin_protected")

        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertEqual(self.admin.role, User.Role.ADMIN)

        # With a second active admin, the first can be demoted/deactivated
        User.objects.create_user(
            username="admin_backup",
            password="BackupAdminPass123",
            role=User.Role.ADMIN,
        )
        ok_demote = self.client.patch(
            f"/api/users/{self.admin.id}/",
            {"role": "AUDITOR"},
            format="json",
        )
        self.assertEqual(ok_demote.status_code, 200)

    def test_token_revoked_on_deactivation_role_change_and_password_reset(self):
        # 1. Deactivation revokes token and blocks login
        tech_token = self._auth_as(self.tech)
        self._auth_as(self.admin)
        self.assertEqual(
            self.client.patch(
                f"/api/users/{self.tech.id}/", {"is_active": False}, format="json"
            ).status_code,
            200,
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {tech_token.key}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

        self.client.credentials()
        self.assertEqual(
            self.client.post(
                "/api/auth/login/",
                {"username": "tech_one", "password": "TechPassword-1234"},
                format="json",
            ).status_code,
            401,
        )

        # 2. Role change revokes token
        aud_token = self._auth_as(self.auditor)
        self._auth_as(self.admin)
        self.assertEqual(
            self.client.patch(
                f"/api/users/{self.auditor.id}/",
                {"role": "TECHNICIAN"},
                format="json",
            ).status_code,
            200,
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {aud_token.key}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

        # 3. Password reset revokes token and updates login password
        aud_token_2 = self._auth_as(self.auditor)
        self._auth_as(self.admin)
        reset = self.client.post(
            f"/api/users/{self.auditor.id}/reset-password/",
            {"password": "ResetPassword-9999"},
            format="json",
        )
        self.assertEqual(reset.status_code, 200)
        self.assertNotIn("password", reset.json())

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {aud_token_2.key}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

        self.client.credentials()
        old_login = self.client.post(
            "/api/auth/login/",
            {"username": "auditor_one", "password": "AuditorPassword-123"},
            format="json",
        )
        self.assertEqual(old_login.status_code, 401)

        new_login = self.client.post(
            "/api/auth/login/",
            {"username": "auditor_one", "password": "ResetPassword-9999"},
            format="json",
        )
        self.assertEqual(new_login.status_code, 200)
