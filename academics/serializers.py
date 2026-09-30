from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from accounts.models import User
from .models import Attendance, GroupMembership, StudyGroup, Subject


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


class StudyGroupSerializer(serializers.ModelSerializer):
    """Read shape for groups. Expects querysets annotated with_student_count()."""

    subject = SubjectBriefSerializer(read_only=True)
    teacher = UserBriefSerializer(read_only=True)
    student_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = StudyGroup
        fields = ["id", "name", "subject", "teacher", "student_count", "is_active", "created_at"]
        read_only_fields = fields


class StudyGroupWriteSerializer(serializers.ModelSerializer):
    subject = serializers.PrimaryKeyRelatedField(queryset=Subject.objects.all())
    teacher = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.TEACHER),
        allow_null=True,
        required=False,
    )

    class Meta:
        model = StudyGroup
        fields = ["name", "subject", "teacher", "is_active"]

    def validate_subject(self, subject):
        changing = self.instance is None or self.instance.subject_id != subject.id
        if changing and not subject.is_active:
            raise serializers.ValidationError("This subject is archived.")
        return subject

    def validate_teacher(self, teacher):
        if teacher is not None and not teacher.is_active:
            raise serializers.ValidationError("This teacher's account is deactivated.")
        return teacher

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
        return attrs

    def create(self, validated_data):
        return StudyGroup.objects.create(created_by=self.context["request"].user, **validated_data)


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
