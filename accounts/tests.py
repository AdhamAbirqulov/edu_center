from django.core.cache import cache
from rest_framework import status
from rest_framework.test import APITestCase

from .models import User

PASSWORD = "Str0ngPass!x"


class AuthFlowTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = User.objects.create_user("+998900000004", "Student A", "student", password=PASSWORD)

    def setUp(self):
        cache.clear()  # login throttle counters live in the cache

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

    def test_login_is_rate_limited(self):
        body = {"phone_number": self.student.phone_number, "password": "wrong"}
        for _ in range(10):
            self.assertEqual(self.client.post("/api/v1/auth/login/", body).status_code, 400)

        r = self.client.post("/api/v1/auth/login/", body)
        self.assertEqual(r.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(r.data["code"], "throttled")
        # Even the right password is refused until the window passes.
        r = self.client.post("/api/v1/auth/login/", {**body, "password": PASSWORD})
        self.assertEqual(r.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


class UserManagementTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("+998900000001", "Admin", password=PASSWORD)
        cls.other_admin = User.objects.create_superuser("+998900000009", "Admin Two", password=PASSWORD)
        cls.teacher = User.objects.create_user("+998900000002", "Teacher A", "teacher", password=PASSWORD)
        cls.student = User.objects.create_user("+998900000004", "Student A", "student", password=PASSWORD)

    def setUp(self):
        cache.clear()
        self.client.force_authenticate(self.admin)

    def create(self, **overrides):
        body = {"phone_number": "+998901112233", "full_name": "New Student", "role": "student", "password": PASSWORD}
        return self.client.post("/api/v1/users/", {**body, **overrides})

    # ---- creating users ----

    def test_admin_creates_student(self):
        r = self.create()
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(User.objects.get(phone_number="+998901112233").created_by, self.admin)

    def test_weak_passwords_rejected(self):
        for weak in ("12345678", "password", "+998901112233"):
            r = self.create(password=weak)
            self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST, weak)
            self.assertIn("password", r.data["fields"], weak)
        self.assertFalse(User.objects.filter(phone_number="+998901112233").exists())

    def test_cannot_create_admin(self):
        self.assertEqual(self.create(role="admin").status_code, status.HTTP_400_BAD_REQUEST)

    def test_non_admin_cannot_manage_users(self):
        self.client.force_authenticate(self.teacher)
        self.assertEqual(self.create().status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get("/api/v1/users/students/").status_code, status.HTTP_403_FORBIDDEN)

    def test_lists_split_by_role(self):
        r = self.client.get("/api/v1/users/teachers/")
        self.assertEqual([u["id"] for u in r.data["results"]], [self.teacher.id])

    # ---- protecting admin accounts ----

    def test_admin_cannot_deactivate_or_demote_self(self):
        url = f"/api/v1/users/{self.admin.id}/"
        self.assertEqual(self.client.patch(url, {"is_active": False}).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.patch(url, {"role": "teacher"}).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.delete(url).status_code, status.HTTP_403_FORBIDDEN)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active and self.admin.is_admin)

    def test_admin_can_still_edit_own_name(self):
        r = self.client.patch(f"/api/v1/users/{self.admin.id}/", {"full_name": "Boss", "role": "admin"})
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)

    def test_admin_cannot_touch_other_admin(self):
        url = f"/api/v1/users/{self.other_admin.id}/"
        self.assertEqual(self.client.delete(url).status_code, status.HTTP_403_FORBIDDEN)
        r = self.client.post(f"{url}change-password/", {"new_password": "An0therStr0ng!"})
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_deactivate_and_reactivate_student(self):
        url = f"/api/v1/users/{self.student.id}/"
        self.assertEqual(self.client.delete(url).status_code, status.HTTP_204_NO_CONTENT)
        self.student.refresh_from_db()
        self.assertFalse(self.student.is_active)
        self.assertEqual(self.client.patch(url, {"is_active": True}).status_code, status.HTTP_200_OK)

    # ---- password reset ----

    def test_password_reset_validates_and_logs_user_out(self):
        self.client.force_authenticate(None)
        login = self.client.post(
            "/api/v1/auth/login/", {"phone_number": self.student.phone_number, "password": PASSWORD}
        )
        student_refresh = login.data["tokens"]["refresh"]

        self.client.force_authenticate(self.admin)
        url = f"/api/v1/users/{self.student.id}/change-password/"
        self.assertEqual(self.client.post(url, {"new_password": "12345678"}).status_code, 400)
        self.assertEqual(self.client.post(url, {"new_password": "An0therStr0ng!"}).status_code, 200)

        self.client.force_authenticate(None)
        r = self.client.post("/api/v1/auth/refresh/", {"refresh": student_refresh})
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)
        r = self.client.post(
            "/api/v1/auth/login/", {"phone_number": self.student.phone_number, "password": "An0therStr0ng!"}
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK)
