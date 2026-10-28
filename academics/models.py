from django.conf import settings
from django.db import models
from django.db.models import Count, Q
from django.db.models.functions import Lower
from django.utils import timezone


class Subject(models.Model):
    """Admin-managed category for groups, e.g. Math, English, History."""

    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "subjects"
        ordering = ["name"]
        constraints = [
            # "Math" and "math" are the same subject.
            models.UniqueConstraint(Lower("name"), name="unique_subject_name_ci"),
        ]

    def __str__(self):
        return self.name


class StudyGroupQuerySet(models.QuerySet):
    def with_student_count(self):
        return self.annotate(
            student_count=Count("memberships", filter=Q(memberships__left_at__isnull=True))
        )

    def visible_to(self, user):
        """Admins see every group, teachers their own, students the ones they belong to."""
        if user.is_admin:
            return self
        if user.is_teacher:
            return self.filter(teacher=user, is_active=True)
        if user.is_student:
            # Subquery instead of a join so it can't skew the student_count annotation.
            current = GroupMembership.objects.filter(student=user, left_at__isnull=True)
            return self.filter(id__in=current.values("group_id"), is_active=True)
        return self.none()


class StudyGroup(models.Model):
    """A class of students taught by one teacher. Named StudyGroup to avoid clashing with auth.Group."""

    name = models.CharField(max_length=150)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="groups")
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="taught_groups",
        limit_choices_to={"role": "teacher"},
    )
    students = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="GroupMembership",
        related_name="study_groups",
    )
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_groups",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = StudyGroupQuerySet.as_manager()

    class Meta:
        db_table = "study_groups"
        ordering = ["subject__name", "name"]
        constraints = [
            models.UniqueConstraint(Lower("name"), "subject", name="unique_group_name_per_subject_ci"),
        ]

    def __str__(self):
        return f"{self.name} ({self.subject})"


class GroupSchedule(models.Model):
    """A recurring weekly lesson time for a study group."""

    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Monday"
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    group = models.ForeignKey(StudyGroup, on_delete=models.CASCADE, related_name="schedules")
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        db_table = "group_schedules"
        ordering = ["weekday", "start_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["group", "weekday", "start_time"],
                name="unique_group_schedule_start",
            ),
            models.CheckConstraint(
                condition=Q(end_time__gt=models.F("start_time")),
                name="group_schedule_end_after_start",
            ),
        ]

    def __str__(self):
        return f"{self.group}: {self.get_weekday_display()} {self.start_time}-{self.end_time}"


class GroupMembership(models.Model):
    """A student's stay in a group. Rows are closed with left_at, never deleted, to keep attendance history valid."""

    group = models.ForeignKey(StudyGroup, on_delete=models.CASCADE, related_name="memberships")
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="group_memberships",
        limit_choices_to={"role": "student"},
    )
    joined_at = models.DateField(default=timezone.localdate)
    left_at = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "group_memberships"
        ordering = ["-joined_at"]
        constraints = [
            # A student can rejoin later, but can't be in the same group twice at once.
            models.UniqueConstraint(
                fields=["group", "student"],
                condition=Q(left_at__isnull=True),
                name="unique_active_membership",
            ),
            models.CheckConstraint(
                condition=Q(left_at__isnull=True) | Q(left_at__gte=models.F("joined_at")),
                name="membership_left_after_joined",
            ),
        ]

    def __str__(self):
        return f"{self.student} in {self.group}"


class Attendance(models.Model):
    """One student's attendance in one group on one day."""

    class Status(models.TextChoices):
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"
        LATE = "late", "Late"
        EXCUSED = "excused", "Excused"

    group = models.ForeignKey(StudyGroup, on_delete=models.CASCADE, related_name="attendance")
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="attendance",
    )
    date = models.DateField()
    status = models.CharField(max_length=10, choices=Status.choices)
    note = models.CharField(max_length=255, blank=True)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "attendance"
        ordering = ["-date", "student__full_name"]
        constraints = [
            models.UniqueConstraint(fields=["group", "student", "date"], name="unique_attendance_per_day"),
        ]
        indexes = [
            models.Index(fields=["group", "date"]),
            models.Index(fields=["student", "date"]),
        ]

    def __str__(self):
        return f"{self.student} – {self.group} – {self.date}: {self.status}"
