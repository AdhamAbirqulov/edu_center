from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from academics.models import Subject
from accounts.models import User

PASSWORD = "Str0ngPass!x"


class ApiConventionsTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("+998900000001", "Admin", password=PASSWORD)
        cls.student = User.objects.create_user("+998900000004", "Student A", "student", password=PASSWORD)

    # ---- error format ----

    def test_validation_error_shape(self):
        self.client.force_authenticate(self.admin)
        r = self.client.post("/api/v1/subjects/", {}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(r.data["code"], "validation_error")
        self.assertEqual(r.data["message"], "This field is required.")
        self.assertIn("name", r.data["fields"])

    def test_non_field_validation_error_shape(self):
        r = self.client.post("/api/v1/auth/login/", {"phone_number": "+998900000004", "password": "wrong"})
        self.assertEqual(r.data["code"], "validation_error")
        self.assertEqual(r.data["message"], "Invalid phone number or password.")
        self.assertIn("non_field_errors", r.data["fields"])

    def test_not_authenticated_shape(self):
        r = self.client.get("/api/v1/subjects/")
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(r.data, {"code": "not_authenticated", "message": r.data["message"]})

    def test_invalid_token_shape(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer garbage")
        r = self.client.get("/api/v1/subjects/")
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(r.data["code"], "token_not_valid")
        self.assertTrue(r.data["message"])

    def test_permission_denied_shape(self):
        self.client.force_authenticate(self.student)
        r = self.client.post("/api/v1/subjects/", {"name": "X"})
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(r.data, {"code": "permission_denied", "message": "Only admin can perform this action"})

    def test_not_found_shape(self):
        self.client.force_authenticate(self.admin)
        r = self.client.get("/api/v1/groups/99999/")
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(r.data["code"], "not_found")

    # ---- pagination ----

    def test_lists_are_paginated(self):
        Subject.objects.bulk_create(Subject(name=f"Subject {i:02}") for i in range(25))
        self.client.force_authenticate(self.admin)

        r = self.client.get("/api/v1/subjects/")
        self.assertEqual(r.data["count"], 25)
        self.assertEqual(len(r.data["results"]), 20)
        self.assertIsNotNone(r.data["next"])

        r = self.client.get("/api/v1/subjects/", {"page": 2, "page_size": 10})
        self.assertEqual(r.data["results"][0]["name"], "Subject 10")

        r = self.client.get("/api/v1/subjects/", {"page_size": 1000})
        self.assertEqual(len(r.data["results"]), 25)  # capped at 100, all 25 fit

    # ---- CORS ----

    @override_settings(CORS_ALLOWED_ORIGINS=["http://localhost:5173"])
    def test_cors_allows_configured_origin_only(self):
        preflight = {
            "HTTP_ORIGIN": "http://localhost:5173",
            "HTTP_ACCESS_CONTROL_REQUEST_METHOD": "POST",
            "HTTP_ACCESS_CONTROL_REQUEST_HEADERS": "authorization,content-type",
        }
        r = self.client.options("/api/v1/auth/login/", **preflight)
        self.assertEqual(r.headers.get("access-control-allow-origin"), "http://localhost:5173")
        self.assertIn("authorization", r.headers.get("access-control-allow-headers", ""))

        r = self.client.options("/api/v1/auth/login/", **{**preflight, "HTTP_ORIGIN": "http://evil.example"})
        self.assertNotIn("access-control-allow-origin", r.headers)
