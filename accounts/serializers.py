from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers
from .models import User
from .tokens import revoke_user_tokens


def run_password_validators(password, user, field=None):
    """Apply settings.AUTH_PASSWORD_VALIDATORS and surface failures as DRF errors."""
    try:
        validate_password(password, user)
    except DjangoValidationError as e:
        messages = list(e.messages)
        raise serializers.ValidationError({field: messages} if field else messages)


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

    def validate(self, attrs):
        # An unsaved user lets the similarity validator compare against phone and name.
        candidate = User(phone_number=attrs.get("phone_number"), full_name=attrs.get("full_name"))
        run_password_validators(attrs["password"], candidate, field="password")
        return attrs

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

    def validate(self, attrs):
        # Stops an admin locking themselves (or another admin) out through the API.
        if self.instance and self.instance.is_admin:
            for field in ("role", "is_active"):
                if field in attrs and attrs[field] != getattr(self.instance, field):
                    raise serializers.ValidationError(
                        {field: "An admin's role and status can only be changed in the Django admin panel."}
                    )
        return attrs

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

    def validate_new_password(self, value):
        run_password_validators(value, self.context["target_user"])
        return value

    @transaction.atomic
    def save(self, **kwargs):
        user = self.context["target_user"]
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password"])
        # Whoever had the old password must not stay logged in.
        revoke_user_tokens(user)
        return user
        