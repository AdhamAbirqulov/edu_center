"""
Every API error has the same shape, so the frontend can handle them in one place:

    {
      "code": "validation_error",          # machine-readable, stable
      "message": "This field is required.",  # human-readable summary
      "fields": {"name": ["This field is required."]}   # only for validation errors
    }
"""
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions
from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    # Convert Django's exceptions the same way DRF does, so we can read their codes.
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()

    response = exception_handler(exc, context)
    if response is None:
        return None  # Unhandled error → Django's 500 handling.

    if isinstance(exc, exceptions.ValidationError):
        fields = exc.detail if isinstance(exc.detail, dict) else {"non_field_errors": exc.detail}
        response.data = {
            "code": "validation_error",
            "message": _first_message(fields) or "Invalid input.",
            "fields": fields,
        }
        return response

    detail = exc.detail if isinstance(exc, exceptions.APIException) else str(exc)
    if isinstance(detail, dict):
        # simplejwt puts {"detail": ..., "code": ..., "messages": [...]} here.
        code = str(detail.get("code", getattr(exc, "default_code", "error")))
        message = str(detail.get("detail", ""))
    else:
        code = str(getattr(detail, "code", None) or getattr(exc, "default_code", "error"))
        message = str(detail)

    response.data = {"code": code, "message": message}
    return response


def _first_message(detail):
    """Depth-first search for the first error string in nested dicts/lists."""
    if isinstance(detail, dict):
        for value in detail.values():
            if (found := _first_message(value)) is not None:
                return found
    elif isinstance(detail, list):
        for value in detail:
            if (found := _first_message(value)) is not None:
                return found
    elif detail:
        return str(detail)
    return None
