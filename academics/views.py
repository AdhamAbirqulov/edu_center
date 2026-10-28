from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import generics, serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdmin, IsAdminOrReadOnly, IsStudent
from .models import Attendance, GroupMembership, GroupSchedule, StudyGroup, Subject
from .serializers import (
    AddStudentsSerializer,
    AttendanceSerializer,
    MarkAttendanceSerializer,
    MembershipSerializer,
    StudyGroupSerializer,
    StudyGroupWriteSerializer,
    StudentHomeSerializer,
    SubjectSerializer,
)


def get_visible_group(user, group_id):
    """404 for groups the user can't see, so their existence isn't leaked."""
    return get_object_or_404(StudyGroup.objects.visible_to(user), pk=group_id)


def can_manage_group(user, group):
    return user.is_admin or (user.is_teacher and group.teacher_id == user.id)


@extend_schema(tags=["Student Home"])
class StudentHomeView(APIView):
    """Summary for the authenticated student; clients style it independently."""

    permission_classes = [IsStudent]

    @extend_schema(
        responses={200: StudentHomeSerializer},
        summary="Get the current student's home summary",
        description=(
            "Returns active groups the student currently belongs to, attendance counts "
            "for those groups, the five most recent attendance records, and today's "
            "scheduled sessions."
        ),
    )
    def get(self, request):
        student = request.user
        group_ids = GroupMembership.objects.filter(
            student=student, left_at__isnull=True, group__is_active=True
        ).values_list("group_id", flat=True)
        groups = (
            StudyGroup.objects.filter(id__in=group_ids)
            .select_related("subject", "teacher")
            .with_student_count()
            .order_by("subject__name", "name", "id")
        )
        attendance = Attendance.objects.filter(student=student, group_id__in=group_ids)
        counts = attendance.aggregate(
            total=Count("id"),
            present=Count("id", filter=Q(status=Attendance.Status.PRESENT)),
            absent=Count("id", filter=Q(status=Attendance.Status.ABSENT)),
            late=Count("id", filter=Q(status=Attendance.Status.LATE)),
            excused=Count("id", filter=Q(status=Attendance.Status.EXCUSED)),
        )
        attended = counts["present"] + counts["late"]
        counts["attendance_rate"] = round(attended * 100 / counts["total"]) if counts["total"] else 0
        recent = attendance.select_related("group").order_by("-date", "-id")[:5]
        today_classes = (
            GroupSchedule.objects.filter(
                group_id__in=group_ids,
                weekday=timezone.localdate().weekday(),
                group__is_active=True,
            )
            .select_related("group", "group__subject", "group__teacher")
            .order_by("start_time", "group__name")
        )
        payload = {
            "student": student,
            "groups": groups,
            "attendance_summary": counts,
            "recent_attendance": recent,
            "today_classes": today_classes,
        }
        return Response(StudentHomeSerializer(payload).data)


# ---------- Subjects ----------

@extend_schema(tags=["Subjects"])
class SubjectListCreateView(generics.ListCreateAPIView):
    """Everyone can list subjects; only admin creates them."""

    serializer_class = SubjectSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        qs = Subject.objects.all()
        if not self.request.user.is_admin:
            qs = qs.filter(is_active=True)
        return qs


@extend_schema(tags=["Subjects"])
class SubjectDetailView(generics.RetrieveUpdateDestroyAPIView):
    """DELETE archives the subject instead of removing it."""

    serializer_class = SubjectSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        qs = Subject.objects.all()
        if not self.request.user.is_admin:
            qs = qs.filter(is_active=True)
        return qs

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])


# ---------- Groups ----------

class GroupQuerysetMixin:
    def get_queryset(self):
        return (
            StudyGroup.objects.visible_to(self.request.user)
            .select_related("subject", "teacher")
            .with_student_count()
            # Explicit: Meta.ordering is dropped for aggregated (GROUP BY) queries, and pages need a stable order.
            .order_by("subject__name", "name", "id")
        )

    def get_serializer_class(self):
        if self.request.method in ("POST", "PUT", "PATCH"):
            return StudyGroupWriteSerializer
        return StudyGroupSerializer

    def read_response(self, group, status_code=status.HTTP_200_OK):
        # Re-fetch so the response carries the annotated student_count.
        group = self.get_queryset().get(pk=group.pk)
        return Response(StudyGroupSerializer(group).data, status=status_code)


@extend_schema_view(
    get=extend_schema(
        parameters=[
            OpenApiParameter("subject", int, description="Filter by subject id"),
            OpenApiParameter("teacher", int, description="Filter by teacher id (admin)"),
            OpenApiParameter("is_active", bool, description="Filter by active state (admin)"),
        ],
    ),
    post=extend_schema(request=StudyGroupWriteSerializer, responses={201: StudyGroupSerializer}),
)
@extend_schema(tags=["Groups"])
class GroupListCreateView(GroupQuerysetMixin, generics.ListCreateAPIView):
    """Admin sees all groups, a teacher their own, a student the ones they're in."""

    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if subject := params.get("subject"):
            qs = qs.filter(subject_id=subject)
        if teacher := params.get("teacher"):
            qs = qs.filter(teacher_id=teacher)
        if (is_active := params.get("is_active")) is not None:
            qs = qs.filter(is_active=is_active.lower() in ("1", "true", "yes"))
        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        group = serializer.save()
        return self.read_response(group, status.HTTP_201_CREATED)


@extend_schema_view(
    put=extend_schema(request=StudyGroupWriteSerializer, responses={200: StudyGroupSerializer}),
    patch=extend_schema(request=StudyGroupWriteSerializer, responses={200: StudyGroupSerializer}),
)
@extend_schema(tags=["Groups"])
class GroupDetailView(GroupQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    """DELETE archives the group instead of removing it."""

    permission_classes = [IsAdminOrReadOnly]

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        group = serializer.save()
        return self.read_response(group)

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])


# ---------- Group membership ----------

@extend_schema(tags=["Groups"])
class GroupStudentsView(APIView):
    """Current students of a group. Admin and the group's teacher can list; only admin adds."""

    @extend_schema(responses={200: MembershipSerializer(many=True)}, summary="List current students")
    def get(self, request, group_id):
        group = get_visible_group(request.user, group_id)
        if not can_manage_group(request.user, group):
            raise PermissionDenied("Only admin or this group's teacher can see its students.")

        memberships = (
            group.memberships.filter(left_at__isnull=True)
            .select_related("student")
            .order_by("student__full_name")
        )
        return Response(MembershipSerializer(memberships, many=True).data)

    @extend_schema(
        request=AddStudentsSerializer,
        responses={201: MembershipSerializer(many=True)},
        summary="Add students to a group (admin)",
    )
    def post(self, request, group_id):
        if not request.user.is_admin:
            raise PermissionDenied("Only admin can add students to a group.")
        group = get_visible_group(request.user, group_id)
        if not group.is_active:
            raise serializers.ValidationError("Cannot add students to an archived group.")

        serializer = AddStudentsSerializer(data=request.data, context={"group": group})
        serializer.is_valid(raise_exception=True)
        serializer.save()

        added = group.memberships.filter(
            student_id__in=serializer.validated_data["student_ids"], left_at__isnull=True
        ).select_related("student")
        return Response(MembershipSerializer(added, many=True).data, status=status.HTTP_201_CREATED)


@extend_schema(tags=["Groups"])
class GroupStudentRemoveView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(responses={204: None}, summary="Remove a student from a group (admin)")
    def delete(self, request, group_id, student_id):
        membership = get_object_or_404(
            GroupMembership, group_id=group_id, student_id=student_id, left_at__isnull=True
        )
        membership.left_at = timezone.localdate()
        membership.save(update_fields=["left_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------- Attendance ----------

class AttendanceFilterSerializer(serializers.Serializer):
    date = serializers.DateField(required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    student = serializers.IntegerField(required=False)


@extend_schema(tags=["Attendance"])
class GroupAttendanceView(generics.GenericAPIView):
    """
    GET: admin and the group's teacher see everyone; a student sees only their own records.
    PUT: admin or the group's teacher marks attendance for one date (re-sending overwrites).
    """

    serializer_class = AttendanceSerializer

    @extend_schema(
        parameters=[AttendanceFilterSerializer],
        responses={200: AttendanceSerializer(many=True)},
        summary="List attendance for a group (paginated)",
    )
    def get(self, request, group_id):
        group = get_visible_group(request.user, group_id)

        filters = AttendanceFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        f = filters.validated_data

        qs = group.attendance.select_related("student", "marked_by")
        if not can_manage_group(request.user, group):
            qs = qs.filter(student=request.user)
        elif "student" in f:
            qs = qs.filter(student_id=f["student"])

        if "date" in f:
            qs = qs.filter(date=f["date"])
        if "date_from" in f:
            qs = qs.filter(date__gte=f["date_from"])
        if "date_to" in f:
            qs = qs.filter(date__lte=f["date_to"])

        # History grows every lesson, so this list is paginated like the generic list views.
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(AttendanceSerializer(page, many=True).data)

    @extend_schema(
        request=MarkAttendanceSerializer,
        responses={200: AttendanceSerializer(many=True)},
        summary="Mark attendance for one date (admin or the group's teacher)",
    )
    def put(self, request, group_id):
        group = get_visible_group(request.user, group_id)
        if not can_manage_group(request.user, group):
            raise PermissionDenied("Only this group's teacher or admin can mark attendance.")
        if not group.is_active:
            raise serializers.ValidationError("Cannot mark attendance for an archived group.")

        serializer = MarkAttendanceSerializer(
            data=request.data, context={"group": group, "request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        records = group.attendance.filter(date=serializer.validated_data["date"]).select_related(
            "student", "marked_by"
        )
        return Response(AttendanceSerializer(records, many=True).data)
