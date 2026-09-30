from django.db import models

# Create your models here.
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager
from django.core.validators import RegexValidator

phone_validator = RegexValidator(
    regex=r"^\+998\d{9}$", 
    message="Phone number must be in the format: '+998901234567'",
)

class UserManager(BaseUserManager):
    def create_user(self, phone_number, full_name, role, password=None, **extra_fields):
        if not phone_number:
            raise ValueError("Phone number is required")
        if not full_name:
            raise ValueError("Full name is required")
        if not password:
            raise ValueError("Password is required")
        
        user = self.model(
            phone_number=phone_number,
            full_name=full_name,
            role=role,
            **extra_fields,
            
        )
        user.set_password(password)
        user.save(using = self._db)
        return user
    
    def create_superuser(self, phone_number, full_name, password=None, **extra_fields):
        extra_fields.setdefault('role', User.Role.ADMIN)
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        
        
        
        if extra_fields.get("role") != User.Role.ADMIN:
            raise ValueError("Superuser must have role=admin")
        
        return self.create_user(phone_number, full_name, password=password, **extra_fields)
    
class User(AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        TEACHER = "teacher", "Teacher"
        STUDENT = "student", "Student"
        
        
    phone_number = models.CharField(
        max_length=13,
        unique=True,
        validators=[phone_validator],
        
    )
    full_name = models.CharField(max_length=150)
    role = models.CharField(max_length=10, choices=Role.choices)
    
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    
    created_by = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_users",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    objects = UserManager()
    
    USERNAME_FIELD = "phone_number"
    REQUIRED_FIELDS = ["full_name", "role"]
    
    class Meta:
        db_table = "users"
        indexes = [
            models.Index(fields=["role"]),
            models.Index(fields=["phone_number"]),
        ]
    def __str__(self):
        return f"{self.full_name} ({self.role})"
    
    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN
    
    @property
    def is_teacher(self):
        return self.role == self.Role.TEACHER
    
    @property
    def is_student(self):
        return self.role == self.Role.STUDENT