from django.urls import path
from rest_framework_simplejwt.views import TokenBlacklistView, TokenRefreshView

from . import views


urlpatterns = [
    path("auth/login/", views.LoginView.as_view(), name="login"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("auth/logout/", TokenBlacklistView.as_view(), name="logout"),
    path("auth/me/", views.MeView.as_view(), name="me"),

    path("users/", views.CreateUserView.as_view(), name="create-user"),
    path("users/students/", views.StudentListView.as_view(), name="list-students"),
    path("users/teachers/", views.TeacherListView.as_view(), name="list-teachers"),
    path("users/<int:pk>/", views.UserDetailView.as_view(), name="user-detail"),
    path("users/<int:user_id>/change-password/", views.ChangeUserPasswordView.as_view(), name="change-password"),
]
