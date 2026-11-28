import os
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

User = get_user_model()


class HealthEndpointTests(TestCase):
    def test_health_returns_200_without_authentication(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)

    def test_health_response_body_is_ok(self):
        response = self.client.get("/health/")
        self.assertEqual(response.json(), {"status": "ok"})


class SeedDemoUsersTests(TestCase):
    def _eval_env(self):
        return {
            "EVAL_ADMIN_USERNAME": "demo_admin",
            "EVAL_ADMIN_PASSWORD": "AdminPass-123456",
            "EVAL_AUDITOR_USERNAME": "demo_auditor",
            "EVAL_AUDITOR_PASSWORD": "AuditorPass-123456",
            "EVAL_TECHNICIAN_USERNAME": "demo_technician",
            "EVAL_TECHNICIAN_PASSWORD": "TechPass-123456",
        }

    def test_seed_demo_creates_three_users_with_hashed_passwords_and_is_idempotent(self):
        env = self._eval_env()
        out = StringIO()

        with patch.dict(os.environ, env, clear=True):
            call_command("seed_demo", stdout=out)
            self.assertEqual(User.objects.count(), 3)

            admin = User.objects.get(username="demo_admin")
            auditor = User.objects.get(username="demo_auditor")
            tech = User.objects.get(username="demo_technician")

            self.assertEqual(admin.role, User.Role.ADMIN)
            self.assertFalse(admin.is_superuser)
            self.assertEqual(auditor.role, User.Role.AUDITOR)
            self.assertEqual(tech.role, User.Role.TECHNICIAN)

            self.assertNotEqual(admin.password, env["EVAL_ADMIN_PASSWORD"])
            self.assertTrue(admin.check_password(env["EVAL_ADMIN_PASSWORD"]))
            self.assertTrue(auditor.check_password(env["EVAL_AUDITOR_PASSWORD"]))
            self.assertTrue(tech.check_password(env["EVAL_TECHNICIAN_PASSWORD"]))
            self.assertNotIn(env["EVAL_ADMIN_PASSWORD"], out.getvalue())

            # Second run: no duplicates, updates password/role/active cleanly
            tech.role = User.Role.AUDITOR
            tech.is_active = False
            tech.save()

            call_command("seed_demo", stdout=out)
            self.assertEqual(User.objects.count(), 3)
            tech.refresh_from_db()
            self.assertEqual(tech.role, User.Role.TECHNICIAN)
            self.assertTrue(tech.is_active)

    def test_seed_demo_missing_var_fails_and_creates_nothing(self):
        env = self._eval_env()
        del env["EVAL_AUDITOR_PASSWORD"]

        with patch.dict(os.environ, env, clear=True):
            with self.assertRaisesMessage(CommandError, "EVAL_AUDITOR_PASSWORD"):
                call_command("seed_demo")

        self.assertEqual(User.objects.count(), 0)
