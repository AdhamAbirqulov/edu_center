from rest_framework import status
from rest_framework.test import APITestCase

from .models import User

PASSWORD = "Str0ngPass!x"


class AuthFlowTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = User.objects.create_user("+998900000004", "Student A", "student", password=PASSWORD)

    def login(self):
        return self.client.post(
            "/api/v1/auth/login/", {"phone_number": self.student.phone_number, "password": PASSWORD}
        )

    def test_login_refresh_and_me(self):
        r = self.login()
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        tokens = r.data["tokens"]

        r = self.client.post("/api/v1/auth/refresh/", {"refresh": tokens["refresh"]})
        self.assertEqual(r.status_code, status.HTTP_200_OK)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        r = self.client.get("/api/v1/auth/me/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertEqual(r.data["id"], self.student.id)

    def test_refresh_rejected_after_deactivation(self):
        refresh = self.login().data["tokens"]["refresh"]
        self.student.is_active = False
        self.student.save()

        r = self.client.post("/api/v1/auth/refresh/", {"refresh": refresh})
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_rotates_and_old_refresh_token_stops_working(self):
        old_refresh = self.login().data["tokens"]["refresh"]

        r = self.client.post("/api/v1/auth/refresh/", {"refresh": old_refresh})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertIn("refresh", r.data)
        self.assertNotEqual(r.data["refresh"], old_refresh)

        r = self.client.post("/api/v1/auth/refresh/", {"refresh": old_refresh})
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_blacklists_refresh_token(self):
        refresh = self.login().data["tokens"]["refresh"]

        r = self.client.post("/api/v1/auth/logout/", {"refresh": refresh})
        self.assertEqual(r.status_code, status.HTTP_200_OK)

        r = self.client.post("/api/v1/auth/refresh/", {"refresh": refresh})
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_old_unversioned_urls_are_gone(self):
        self.assertEqual(self.client.post("/accounts/login/").status_code, status.HTTP_404_NOT_FOUND)
