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
