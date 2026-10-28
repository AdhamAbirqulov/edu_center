from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from rest_framework.throttling import ScopedRateThrottle
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, extend_schema_view, OpenApiResponse

from .models import User
from .permissions import IsAdmin
from .serializers import UserSerializer, CreateUserSerializer, UpdateUserSerializer, ChangePasswordSerializer, LoginSerializer
from .tokens import tokens_for_user



class LoginView(APIView):
    """Anyone can attempt login — no permission_classes restriction here."""
    
    permission_classes = []
    # Limits password guessing: see "login" in DEFAULT_THROTTLE_RATES.
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(
        request=LoginSerializer,
        responses={200: OpenApiResponse(description="Returns user info and JWT token")},
        summary="Login with phone number and password",
        tags=["Auth"]
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context = {"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        
        return Response({
            "user": UserSerializer(user).data,
            "tokens": tokens_for_user(user),
        },
            status=status.HTTP_200_OK,          
                        )
        
class MeView(APIView):
    """Returns the currently authenticated user's own info."""
    
    @extend_schema(
        responses={200: UserSerializer},
        summary="Get currently authenticated user's info",
        tags=["Auth"],
    )
    def get(self, request):
        return Response(UserSerializer(request.user).data)
    
class CreateUserView(generics.CreateAPIView):
    """Admin creates a teacher or student account."""
    serializer_class = CreateUserSerializer
    permission_classes = [IsAdmin]
    
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception = True)
        user = serializer.save()
        
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)
    
class StudentListView(generics.ListAPIView):
    """Admin's all students table"""
    
    serializer_class = UserSerializer
    permission_classes = [IsAdmin]
    
    def get_queryset(self):
        return User.objects.filter(role = User.Role.STUDENT).order_by("-created_at")

class TeacherListView(generics.ListAPIView):
    """Admin's teacher list — separate from the students table."""
    
    serializer_class = UserSerializer
    permission_classes = [IsAdmin]
    
    def get_queryset(self):
        return User.objects.filter(role=User.Role.TEACHER).order_by("-created_at")
    
@extend_schema_view(
    put=extend_schema(request=UpdateUserSerializer, responses={200: UserSerializer}),
    patch=extend_schema(request=UpdateUserSerializer, responses={200: UserSerializer}),
)
class UserDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Admin view, updates, or deactivate a single user."""

    permission_classes = [IsAdmin]
    queryset = User.objects.all()

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return UpdateUserSerializer
        return UserSerializer

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        user = self.get_object()
        serializer = self.get_serializer(user, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        return Response(UserSerializer(user).data, status=status.HTTP_200_OK)

    def destroy(self, request, *args, **kwargs):
        user = self.get_object()
        if user.is_admin:
            raise PermissionDenied("Admin accounts can only be deactivated in the Django admin panel.")
        user.is_active = False
        user.save(update_fields = ["is_active"])
        return Response(status=status.HTTP_204_NO_CONTENT)
    
class ChangeUserPasswordView(APIView):
    """Admin resets a user's password and logs them out everywhere. No self-service path exists."""
    
    permission_classes = [IsAdmin]

    @extend_schema(
        request=ChangePasswordSerializer,
        responses={200: OpenApiResponse(description="Password updated")},
        summary="Admin resets a user's password",
    )
    def post(self, request, user_id):
        target_user = get_object_or_404(User, id=user_id)
        # Resetting another admin's password would be an account takeover.
        if target_user.is_admin and target_user != request.user:
            raise PermissionDenied("You cannot reset another admin's password.")

        serializer = ChangePasswordSerializer(
            data = request.data, 
            context = {"target_user": target_user},
            
        )

        serializer.is_valid(raise_exception=True)
        serializer.save()
        
        return Response({"status": "password updated"}, status=status.HTTP_200_OK)