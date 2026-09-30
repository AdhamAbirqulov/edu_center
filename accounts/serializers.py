from django.contrib.auth import authenticate
from rest_framework import serializers
from .models import User


class UserSerializer(serializers.ModelSerializer):
    """Read-only representation — used for listing users and 'who am I'."""
    
    class Meta:
        model = User
        fields = [
            "id",
            "phone_number",
            "full_name",
            "role",
            "is_active",
            "created_by",
            "created_at",
            
        ]
        read_only_fields = fields
        
class CreateUserSerializer(serializers.ModelSerializer):
    """Admin creates a teacher or student account. role is picked by admin."""
    
    password = serializers.CharField(write_only = True, min_length = 8)
    
    class Meta:
        model = User
        fields = ["id", "phone_number", "full_name", "role", "password"]
        read_only_fields = ["id"]
        
        
    def validate_role(self, value):
        if value == User.Role.ADMIN:
            raise serializers.ValidationError("Cannot create another admin through this endpoint.")
        return value
    
    def validate_phone_number(self, value):
        if User.objects.filter(phone_number = value).exists():
            raise serializers.ValidationError("A user with this phone number already exists.")
        
        return value
    
    def create(self, validated_data):
        password = validated_data.pop("password")
        request = self.context["request"]
        
        user = User.objects.create_user(
            password = password,
            created_by = request.user,
            **validated_data,
            
        )
        return user

class UpdateUserSerializer(serializers.ModelSerializer):
    """Admin edits a user's profile or (re)activates them. Password has its own endpoint."""

    class Meta:
        model = User
        fields = ["phone_number", "full_name", "role", "is_active"]

    def validate_role(self, value):
        # Keeping an existing admin's role is fine; promoting someone to admin is not.
        if value == User.Role.ADMIN and not (self.instance and self.instance.is_admin):
            raise serializers.ValidationError("Cannot promote a user to admin through this endpoint.")
        return value

class LoginSerializer(serializers.Serializer):
    phone_number = serializers.CharField()
    password = serializers.CharField(write_only = True)
    
    
    def validate(self, attrs):
        user = authenticate(
            request=self.context.get("request"),
            phone_number = attrs["phone_number"],
            password = attrs["password"],
            
        )
        
        if user is None:
            # ModelBackend returns None for inactive users too, so check separately.
            # Only reveal the deactivated state when the password is correct.
            inactive_user = User.objects.filter(
                phone_number=attrs["phone_number"], is_active=False
            ).first()
            if inactive_user and inactive_user.check_password(attrs["password"]):
                raise serializers.ValidationError("This account has been deactivated.")
            raise serializers.ValidationError("Invalid phone number or password.")

        attrs["user"]=user
        return attrs
    
    
class ChangePasswordSerializer(serializers.Serializer):
    """Admin resets another user's password. Never used for self-service."""

    new_password = serializers.CharField(write_only = True, min_length=8)
    
    def save(self, **kwargs):
        user = self.context["target_user"]
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password"])
        return user
        