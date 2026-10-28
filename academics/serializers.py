from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from accounts.models import User
from .models import Attendance, GroupMembership, GroupSchedule, StudyGroup, Subject


class UserBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "full_name", "phone_number"]
        read_only_fields = fields


class SubjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subject
        fields = ["id", "name", "description", "is_active", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_name(self, value):
        value = value.strip()
        duplicates = Subject.objects.filter(name__iexact=value)
        if self.instance:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError("A subject with this name already exists.")
        return value


class SubjectBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subject
        fields = ["id", "name"]
        read_only_fields = fields


class GroupScheduleSerializer(serializers.ModelSerializer):
    class Meta:
        model = GroupSchedule
        fields = ["id", "weekday", "start_time", "end_time"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if start is not None and end is not None and end <= start:
            raise serializers.ValidationError("End time must be later than start time.")
        return attrs


class StudyGroupSerializer(serializers.ModelSerializer):
    """Read shape for groups. Expects querysets annotated with_student_count()."""

    subject = SubjectBriefSerializer(read_only=True)
    teacher = UserBriefSerializer(read_only=True)
    student_count = serializers.IntegerField(read_only=True)
    schedules = GroupScheduleSerializer(many=True, read_only=True)

    class Meta:
        model = StudyGroup
        fields = ["id", "name", "subject", "teacher", "student_count", "is_active", "created_at", "schedules"]
        read_only_fields = fields


class StudyGroupWriteSerializer(serializers.ModelSerializer):
    subject = serializers.PrimaryKeyRelatedField(queryset=Subject.objects.all())
    teacher = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.TEACHER),
        allow_null=True,
        required=False,
    )
    schedules = GroupScheduleSerializer(many=True, required=False)
    student_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        write_only=True,
        max_length=200,
    )

    class Meta:
        model = StudyGroup
        fields = ["name", "subject", "teacher", "is_active", "schedules", "student_ids"]

    def validate_subject(self, subject):
        changing = self.instance is None or self.instance.subject_id != subject.id
        if changing and not subject.is_active:
            raise serializers.ValidationError("This subject is archived.")
        return subject

    def validate_teacher(self, teacher):
        if teacher is not None and not teacher.is_active:
            raise serializers.ValidationError("This teacher's account is deactivated.")
        return teacher

    def validate_student_ids(self, ids):
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("Student ids must be unique.")
        students = {student.id: student for student in User.objects.filter(id__in=ids)}
        errors = []
        current_ids = set()
        if self.instance:
            current_ids = set(
                GroupMembership.objects.filter(group=self.instance, left_at__isnull=True)
                .values_list("student_id", flat=True)
            )
        for student_id in ids:
            student = students.get(student_id)
            if student is None or not student.is_student:
                errors.append(f"User {student_id} is not a student.")
            elif not student.is_active and student_id not in current_ids:
                errors.append(f"Student {student_id} is deactivated.")
        if errors:
            raise serializers.ValidationError(errors)
        return ids

    def validate(self, attrs):
        name = attrs.get("name", getattr(self.instance, "name", None))
        subject = attrs.get("subject", getattr(self.instance, "subject", None))
        duplicates = StudyGroup.objects.filter(name__iexact=name.strip(), subject=subject)
        if self.instance:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError({"name": "This subject already has a group with this name."})
        if "name" in attrs:
            attrs["name"] = attrs["name"].strip()
        schedules = attrs.get("schedules")
        if schedules is not None:
            starts = [(schedule["weekday"], schedule["start_time"]) for schedule in schedules]
            if len(starts) != len(set(starts)):
                raise serializers.ValidationError({"schedules": "A group cannot have two sessions starting at the same time on the same day."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        schedules = validated_data.pop("schedules", [])
        student_ids = validated_data.pop("student_ids", [])
        group = StudyGroup.objects.create(created_by=self.context["request"].user, **validated_data)
        GroupSchedule.objects.bulk_create(GroupSchedule(group=group, **schedule) for schedule in schedules)
        GroupMembership.objects.bulk_create(
            GroupMembership(group=group, student_id=student_id, joined_at=timezone.localdate())
            for student_id in student_ids
        )
        return group

    @transaction.atomic
    def update(self, instance, validated_data):
        schedules = validated_data.pop("schedules", None)
        student_ids = validated_data.pop("student_ids", None)
        instance = super().update(instance, validated_data)
        if schedules is not None:
            instance.schedules.all().delete()
            GroupSchedule.objects.bulk_create(GroupSchedule(group=instance, **schedule) for schedule in schedules)
        if student_ids is not None:
            today = timezone.localdate()
            current_ids = set(
                instance.memberships.filter(left_at__isnull=True).values_list("student_id", flat=True)
            )
            selected_ids = set(student_ids)
            removed_ids = current_ids - selected_ids
            added_ids = selected_ids - current_ids
            if removed_ids:
                instance.memberships.filter(student_id__in=removed_ids, left_at__isnull=True).update(left_at=today)
            GroupMembership.objects.bulk_create(
                GroupMembership(group=instance, student_id=student_id, joined_at=today)
                for student_id in added_ids
            )
        return instance


class MembershipSerializer(serializers.ModelSerializer):
    student = UserBriefSerializer(read_only=True)

    class Meta:
        model = GroupMembership
        fields = ["id", "student", "joined_at", "left_at"]
        read_only_fields = fields


class AddStudentsSerializer(serializers.Serializer):
    student_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False, max_length=200)
    joined_at = serializers.DateField(required=False)

    def validate_student_ids(self, ids):
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("Student ids must be unique.")

        students = {s.id: s for s in User.objects.filter(id__in=ids)}
        errors = []
        for sid in ids:
            student = students.get(sid)
            if student is None:
                errors.append(f"User {sid} does not exist.")
            elif not student.is_student:
                errors.append(f"User {sid} is not a student.")
            elif not student.is_active:
                errors.append(f"Student {sid} is deactivated.")

        already = GroupMembership.objects.filter(
            group=self.context["group"], student_id__in=ids, left_at__isnull=True
        ).values_list("student_id", flat=True)
        errors += [f"Student {sid} is already in this group." for sid in already]

        if errors:
            raise serializers.ValidationError(errors)
        return ids

    def validate_joined_at(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Join date cannot be in the future.")
        return value

    def save(self):
        joined_at = self.validated_data.get("joined_at", timezone.localdate())
        return GroupMembership.objects.bulk_create(
            GroupMembership(group=self.context["group"], student_id=sid, joined_at=joined_at)
            for sid in self.validated_data["student_ids"]
        )


class AttendanceSerializer(serializers.ModelSerializer):
    student = UserBriefSerializer(read_only=True)
    marked_by = UserBriefSerializer(read_only=True)

    class Meta:
        model = Attendance
        fields = ["id", "date", "student", "status", "note", "marked_by", "updated_at"]
        read_only_fields = fields


class StudentHomeAttendanceSerializer(serializers.ModelSerializer):
    group = serializers.CharField(source="group.name", read_only=True)

    class Meta:
        model = Attendance
        fields = ["id", "group", "date", "status"]
        read_only_fields = fields


class StudentHomeScheduleSerializer(serializers.ModelSerializer):
    group = serializers.CharField(source="group.name", read_only=True)
    subject = serializers.CharField(source="group.subject.name", read_only=True)
    teacher = UserBriefSerializer(source="group.teacher", read_only=True)

    class Meta:
        model = GroupSchedule
        fields = ["id", "group", "subject", "teacher", "weekday", "start_time", "end_time"]
        read_only_fields = fields


class StudentHomeSerializer(serializers.Serializer):
    """Stable, read-only data contract for student home screens."""

    student = UserBriefSerializer()
    groups = StudyGroupSerializer(many=True)
    attendance_summary = serializers.DictField(child=serializers.IntegerField())
    recent_attendance = StudentHomeAttendanceSerializer(many=True)
    today_classes = StudentHomeScheduleSerializer(many=True)


class AttendanceEntrySerializer(serializers.Serializer):
    student = serializers.IntegerField()
    status = serializers.ChoiceField(choices=Attendance.Status.choices)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class MarkAttendanceSerializer(serializers.Serializer):
    """Creates or overwrites attendance for one group on one date."""

    date = serializers.DateField()
    records = AttendanceEntrySerializer(many=True, allow_empty=False)

    def validate_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Cannot mark attendance for a future date.")
        return value

    def validate(self, attrs):
        group = self.context["group"]
        date = attrs["date"]
        ids = [r["student"] for r in attrs["records"]]

        if len(ids) != len(set(ids)):
            raise serializers.ValidationError({"records": "Each student can appear only once."})

        # Only students who were members of the group on that date.
        members_on_date = set(
            GroupMembership.objects.filter(group=group, student_id__in=ids, joined_at__lte=date)
            .filter(Q(left_at__isnull=True) | Q(left_at__gt=date))
            .values_list("student_id", flat=True)
        )
        not_members = [sid for sid in ids if sid not in members_on_date]
        if not_members:
            raise serializers.ValidationError(
                {"records": f"Not members of this group on {date}: {not_members}"}
            )
        return attrs

    @transaction.atomic
    def save(self):
        group = self.context["group"]
        marked_by = self.context["request"].user
        date = self.validated_data["date"]

        Attendance.objects.bulk_create(
            [
                Attendance(
                    group=group,
                    student_id=r["student"],
                    date=date,
                    status=r["status"],
                    note=r["note"],
                    marked_by=marked_by,
                )
                for r in self.validated_data["records"]
            ],
            update_conflicts=True,
            unique_fields=["group", "student", "date"],
            update_fields=["status", "note", "marked_by", "updated_at"],
        )
