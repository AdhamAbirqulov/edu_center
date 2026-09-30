from django.urls import path
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)
from . import views


urlpatterns = [
    # path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    # path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    
    
    path("login/", views.LoginView.as_view(), name="login"),
    path("me/", views.MeView.as_view(), name="me"),
    path("users/", views.CreateUserView.as_view(), name="create-user"),
    path("users/students/", views.StudentListView.as_view(), name="list-students"),
    path("users/teachers/", views.TeacherListView.as_view(), name="list-teachers"),
    path("users/<int:pk>/", views.UserDetailView.as_view(), name="user-detail"),
    path("users/<int:user_id>/change-password/", views.ChangeUserPasswordView.as_view(), name="change-password"),
]