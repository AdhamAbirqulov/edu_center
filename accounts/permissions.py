from rest_framework.permissions import BasePermission, SAFE_METHODS



class IsAdmin(BasePermission):
    """Full access — only admin role."""
    message = "Only admin can perform this action"
    
    def  has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_admin)
    
class IsStudent(BasePermission):
    """Only student role"""
    
    message = "Only student can perform this action"
    
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_student)
    
class IsTeacher(BasePermission):
    """Only teacher role"""
    message = "Only teacher can perform this action"
    
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_teacher)    

class IsAdminOrReadOnly(BasePermission):
    """Any authenticated user can read; only admin can write."""
    message = "Only admin can perform this action"
    
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return request.method in SAFE_METHODS or request.user.is_admin
