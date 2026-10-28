from django.contrib import admin

from .models import Attendance, GroupMembership, GroupSchedule, StudyGroup, Subject


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ["name", "is_active", "created_at"]
    list_filter = ["is_active"]
    search_fields = ["name"]


class GroupMembershipInline(admin.TabularInline):
    model = GroupMembership
    extra = 0
    autocomplete_fields = ["student"]


class GroupScheduleInline(admin.TabularInline):
    model = GroupSchedule
    extra = 1


@admin.register(StudyGroup)
class StudyGroupAdmin(admin.ModelAdmin):
    list_display = ["name", "subject", "teacher", "is_active", "created_at"]
    list_filter = ["subject", "is_active"]
    search_fields = ["name", "teacher__full_name"]
    list_select_related = ["subject", "teacher"]
    autocomplete_fields = ["teacher"]
    readonly_fields = ["created_by", "created_at", "updated_at"]
    inlines = [GroupMembershipInline, GroupScheduleInline]

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ["date", "group", "student", "status", "marked_by"]
    list_filter = ["status", "group__subject", "date"]
    search_fields = ["student__full_name", "group__name"]
    list_select_related = ["group", "student", "marked_by"]
    date_hierarchy = "date"
    readonly_fields = ["marked_by", "created_at", "updated_at"]

    def save_model(self, request, obj, form, change):
        obj.marked_by = request.user
        super().save_model(request, obj, form, change)
