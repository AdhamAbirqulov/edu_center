from datetime import timedelta

from django.db import IntegrityError
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from .models import Attendance, GroupMembership, StudyGroup, Subject

PASSWORD = "Str0ngPass!x"


class AcademicsTestBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("+998900000001", "Admin", password=PASSWORD)
        cls.teacher = User.objects.create_user("+998900000002", "Teacher A", "teacher", password=PASSWORD)
        cls.other_teacher = User.objects.create_user("+998900000003", "Teacher B", "teacher", password=PASSWORD)
        cls.student = User.objects.create_user("+998900000004", "Student A", "student", password=PASSWORD)
        cls.student2 = User.objects.create_user("+998900000005", "Student B", "student", password=PASSWORD)
        cls.outsider = User.objects.create_user("+998900000006", "Student C", "student", password=PASSWORD)

        cls.math = Subject.objects.create(name="Math")
        cls.english = Subject.objects.create(name="English")

        cls.group = StudyGroup.objects.create(name="Math A", subject=cls.math, teacher=cls.teacher)
        cls.other_group = StudyGroup.objects.create(name="English A", subject=cls.english, teacher=cls.other_teacher)

        week_ago = timezone.localdate() - timedelta(days=7)
        for s in (cls.student, cls.student2):
            GroupMembership.objects.create(group=cls.group, student=s, joined_at=week_ago)
        # A student can be in several groups.
        GroupMembership.objects.create(group=cls.other_group, student=cls.student, joined_at=week_ago)

    def as_user(self, user):
        self.client.force_authenticate(user)

    def attendance_url(self, group):
        return reverse("group-attendance", args=[group.id])


class SubjectTests(AcademicsTestBase):
    def test_admin_creates_subject(self):
        self.as_user(self.admin)
        r = self.client.post(reverse("subject-list"), {"name": "History"})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_subject_name_is_case_insensitive_unique(self):
        self.as_user(self.admin)
        r = self.client.post(reverse("subject-list"), {"name": "  math "})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_teacher_can_read_but_not_create(self):
        self.as_user(self.teacher)
        self.assertEqual(self.client.get(reverse("subject-list")).status_code, 200)
        r = self.client.post(reverse("subject-list"), {"name": "History"})
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_delete_archives_and_hides_from_non_admins(self):
        self.as_user(self.admin)
        r = self.client.delete(reverse("subject-detail", args=[self.english.id]))
        self.assertEqual(r.status_code, status.HTTP_204_NO_CONTENT)
        self.english.refresh_from_db()
        self.assertFalse(self.english.is_active)

        self.as_user(self.student)
        names = [s["name"] for s in self.client.get(reverse("subject-list")).data["results"]]
        self.assertEqual(names, ["Math"])

    def test_anonymous_is_rejected(self):
        self.assertEqual(self.client.get(reverse("subject-list")).status_code, 401)


class GroupTests(AcademicsTestBase):
    def test_admin_creates_group(self):
        self.as_user(self.admin)
        r = self.client.post(
            reverse("group-list"),
            {"name": "Math B", "subject": self.math.id, "teacher": self.teacher.id},
        )
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(r.data["subject"]["name"], "Math")
        self.assertEqual(r.data["teacher"]["id"], self.teacher.id)
        self.assertEqual(r.data["student_count"], 0)
        self.assertEqual(StudyGroup.objects.get(name="Math B").created_by, self.admin)

    def test_duplicate_group_name_in_same_subject_rejected(self):
        self.as_user(self.admin)
        r = self.client.post(reverse("group-list"), {"name": "math a", "subject": self.math.id})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_same_group_name_in_other_subject_allowed(self):
        self.as_user(self.admin)
        r = self.client.post(reverse("group-list"), {"name": "Math A", "subject": self.english.id})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)

    def test_teacher_field_must_be_a_teacher(self):
        self.as_user(self.admin)
        r = self.client.post(
            reverse("group-list"), {"name": "X", "subject": self.math.id, "teacher": self.student.id}
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_create_group_in_archived_subject(self):
        self.english.is_active = False
        self.english.save()
        self.as_user(self.admin)
        r = self.client.post(reverse("group-list"), {"name": "X", "subject": self.english.id})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_teacher_sees_only_own_groups(self):
        self.as_user(self.teacher)
        r = self.client.get(reverse("group-list"))
        self.assertEqual([g["id"] for g in r.data["results"]], [self.group.id])
        self.assertEqual(r.data["results"][0]["student_count"], 2)

    def test_teacher_gets_404_for_other_teachers_group(self):
        self.as_user(self.teacher)
        r = self.client.get(reverse("group-detail", args=[self.other_group.id]))
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)

    def test_student_sees_all_their_groups_with_full_counts(self):
        self.as_user(self.student)
        r = self.client.get(reverse("group-list"))
        counts = {g["id"]: g["student_count"] for g in r.data["results"]}
        self.assertEqual(counts, {self.group.id: 2, self.other_group.id: 1})

    def test_teacher_cannot_edit_group(self):
        self.as_user(self.teacher)
        r = self.client.patch(reverse("group-detail", args=[self.group.id]), {"name": "Hacked"})
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_filters_by_subject(self):
        self.as_user(self.admin)
        r = self.client.get(reverse("group-list"), {"subject": self.english.id})
        self.assertEqual([g["id"] for g in r.data["results"]], [self.other_group.id])


class MembershipTests(AcademicsTestBase):
    def url(self, group=None):
        return reverse("group-students", args=[(group or self.group).id])

    def test_admin_adds_students(self):
        self.as_user(self.admin)
        r = self.client.post(self.url(), {"student_ids": [self.outsider.id]}, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(self.group.memberships.filter(left_at__isnull=True).count(), 3)

    def test_cannot_add_existing_member_teacher_or_unknown_user(self):
        self.as_user(self.admin)
        for bad_id in (self.student.id, self.teacher.id, 99999):
            r = self.client.post(self.url(), {"student_ids": [bad_id]}, format="json")
            self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST, bad_id)

    def test_cannot_add_deactivated_student(self):
        self.outsider.is_active = False
        self.outsider.save()
        self.as_user(self.admin)
        r = self.client.post(self.url(), {"student_ids": [self.outsider.id]}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_teacher_lists_own_group_students_but_cannot_add(self):
        self.as_user(self.teacher)
        r = self.client.get(self.url())
        self.assertEqual(len(r.data), 2)
        r = self.client.post(self.url(), {"student_ids": [self.outsider.id]}, format="json")
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_student_cannot_list_classmates(self):
        self.as_user(self.student)
        self.assertEqual(self.client.get(self.url()).status_code, status.HTTP_403_FORBIDDEN)

    def test_remove_keeps_history_and_allows_rejoin(self):
        self.as_user(self.admin)
        r = self.client.delete(reverse("group-student-remove", args=[self.group.id, self.student2.id]))
        self.assertEqual(r.status_code, status.HTTP_204_NO_CONTENT)
        membership = GroupMembership.objects.get(group=self.group, student=self.student2)
        self.assertEqual(membership.left_at, timezone.localdate())

        r = self.client.post(self.url(), {"student_ids": [self.student2.id]}, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(GroupMembership.objects.filter(group=self.group, student=self.student2).count(), 2)

    def test_db_blocks_duplicate_active_membership(self):
        with self.assertRaises(IntegrityError):
            GroupMembership.objects.create(group=self.group, student=self.student)


class AttendanceTests(AcademicsTestBase):
    def payload(self, records, date=None):
        return {"date": str(date or timezone.localdate()), "records": records}

    def test_teacher_marks_attendance_for_own_group(self):
        self.as_user(self.teacher)
        r = self.client.put(
            self.attendance_url(self.group),
            self.payload([
                {"student": self.student.id, "status": "present"},
                {"student": self.student2.id, "status": "late", "note": "10 min"},
            ]),
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.assertEqual(len(r.data), 2)
        record = Attendance.objects.get(student=self.student2)
        self.assertEqual((record.status, record.note, record.marked_by), ("late", "10 min", self.teacher))

    def test_teacher_cannot_mark_other_teachers_group(self):
        self.as_user(self.teacher)
        r = self.client.put(
            self.attendance_url(self.other_group),
            self.payload([{"student": self.student.id, "status": "present"}]),
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(Attendance.objects.exists())

    def test_student_cannot_mark_attendance(self):
        self.as_user(self.student)
        r = self.client.put(
            self.attendance_url(self.group),
            self.payload([{"student": self.student.id, "status": "present"}]),
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_mark_any_group(self):
        self.as_user(self.admin)
        r = self.client.put(
            self.attendance_url(self.other_group),
            self.payload([{"student": self.student.id, "status": "absent"}]),
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK)

    def test_resending_overwrites_instead_of_duplicating(self):
        self.as_user(self.teacher)
        url = self.attendance_url(self.group)
        self.client.put(url, self.payload([{"student": self.student.id, "status": "absent"}]), format="json")
        self.client.put(url, self.payload([{"student": self.student.id, "status": "excused"}]), format="json")
        self.assertEqual(Attendance.objects.count(), 1)
        self.assertEqual(Attendance.objects.get().status, "excused")

    def test_rejects_non_member(self):
        self.as_user(self.teacher)
        r = self.client.put(
            self.attendance_url(self.group),
            self.payload([{"student": self.outsider.id, "status": "present"}]),
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Attendance.objects.exists())

    def test_rejects_dates_outside_membership(self):
        self.as_user(self.teacher)
        before_join = timezone.localdate() - timedelta(days=30)
        r = self.client.put(
            self.attendance_url(self.group),
            self.payload([{"student": self.student.id, "status": "present"}], date=before_join),
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_past_date_allowed_for_student_who_later_left(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        GroupMembership.objects.filter(group=self.group, student=self.student2).update(left_at=timezone.localdate())
        self.as_user(self.teacher)
        url = self.attendance_url(self.group)
        r = self.client.put(url, self.payload([{"student": self.student2.id, "status": "present"}], yesterday), format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        r = self.client.put(url, self.payload([{"student": self.student2.id, "status": "present"}]), format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_rejects_future_date_duplicates_and_bad_status(self):
        self.as_user(self.teacher)
        url = self.attendance_url(self.group)
        tomorrow = timezone.localdate() + timedelta(days=1)
        bad_payloads = [
            self.payload([{"student": self.student.id, "status": "present"}], date=tomorrow),
            self.payload([
                {"student": self.student.id, "status": "present"},
                {"student": self.student.id, "status": "absent"},
            ]),
            self.payload([{"student": self.student.id, "status": "sleeping"}]),
            self.payload([]),
        ]
        for body in bad_payloads:
            r = self.client.put(url, body, format="json")
            self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST, body)

    def test_cannot_mark_archived_group(self):
        self.group.is_active = False
        self.group.save()
        self.as_user(self.admin)
        r = self.client.put(
            self.attendance_url(self.group),
            self.payload([{"student": self.student.id, "status": "present"}]),
            format="json",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_student_sees_only_own_records(self):
        today = timezone.localdate()
        for s in (self.student, self.student2):
            Attendance.objects.create(group=self.group, student=s, date=today, status="present")
        self.as_user(self.student)
        r = self.client.get(self.attendance_url(self.group))
        self.assertEqual([a["student"]["id"] for a in r.data["results"]], [self.student.id])

    def test_teacher_filters_by_date(self):
        today = timezone.localdate()
        Attendance.objects.create(group=self.group, student=self.student, date=today, status="present")
        Attendance.objects.create(
            group=self.group, student=self.student, date=today - timedelta(days=2), status="absent"
        )
        self.as_user(self.teacher)
        r = self.client.get(self.attendance_url(self.group), {"date": str(today)})
        self.assertEqual(r.data["count"], 1)
        r = self.client.get(self.attendance_url(self.group), {"date": "not-a-date"})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
