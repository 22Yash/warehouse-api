from django.test import TestCase


class HealthEndpointTests(TestCase):
    def test_health_returns_200_without_authentication(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)

    def test_health_response_body_is_ok(self):
        response = self.client.get("/health/")
        self.assertEqual(response.json(), {"status": "ok"})
