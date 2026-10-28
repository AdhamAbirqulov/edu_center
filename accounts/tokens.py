from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken


def tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    refresh["full_name"] = user.full_name

    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
    }


def revoke_user_tokens(user):
    """Blacklist every refresh token the user holds, logging them out everywhere.
    Access tokens already issued stay valid until they expire (ACCESS_TOKEN_LIFETIME)."""
    outstanding = OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True)
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=t) for t in outstanding], ignore_conflicts=True
    )
