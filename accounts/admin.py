from django.contrib import admin

# Register your models here.
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User


class UserAdmin(BaseUserAdmin):
    ordering = ["-created_at"]
    list_display = ["phone_number", "full_name", "role", "is_active", "created_by", "created_at"]
    list_filter = ["role", "is_active"]
    search_fields = ["phone_number", "full_name"]
    
    fieldsets = (
        (None, {"fields":("phone_number", "password")}),
        ("Personal info", {"fields": ("full_name", "role")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser")}),
        ("Metadata", {"fields": ("created_by", "created_at", "updated_at")}),
        
    )
    
    add_fieldsets = (
        (
            None, {
                "classes": ("wide",),
                "fields": ("phone_number", "full_name", "role", "password1", "password2")
            }
        ),
    )
    
    readonly_fields = ["created_at", "updated_at"]
    
    
    
admin.site.register(User, UserAdmin)