from django.urls import path

from . import views


urlpatterns = [
    path("home/", views.StudentHomeView.as_view(), name="student-home"),
    path("subjects/", views.SubjectListCreateView.as_view(), name="subject-list"),
    path("subjects/<int:pk>/", views.SubjectDetailView.as_view(), name="subject-detail"),
    path("groups/", views.GroupListCreateView.as_view(), name="group-list"),
    path("groups/<int:pk>/", views.GroupDetailView.as_view(), name="group-detail"),
    path("groups/<int:group_id>/students/", views.GroupStudentsView.as_view(), name="group-students"),
    path(
        "groups/<int:group_id>/students/<int:student_id>/",
        views.GroupStudentRemoveView.as_view(),
        name="group-student-remove",
    ),
    path("groups/<int:group_id>/attendance/", views.GroupAttendanceView.as_view(), name="group-attendance"),
]
