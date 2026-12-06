from django.conf import settings
from django.core.exceptions import ValidationError
from django.middleware.csrf import get_token
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework.views import APIView

from .serializers import (
    LoginSerializer,
    MFAConfirmSerializer,
    PasswordResetConfirmSerializer,
    RegistrationSerializer,
    TokenSerializer,
    UserProfileSerializer,
    UserProfileUpdateSerializer,
    UserSerializer,
)
from .services import (
    authenticate_session,
    begin_totp_enrollment,
    confirm_totp_enrollment,
    create_password_reset,
    get_or_create_profile,
    record_login_attempt,
    register_user,
    reset_password,
    revoke_session,
    update_user_profile,
    use_recovery_code,
    verify_email,
    verify_totp,
)


class AuthenticationThrottle(AnonRateThrottle):
    scope = "authentication"


class CsrfBootstrapView(APIView):
    """SPA calls this once to receive the csrftoken cookie before any mutating request."""

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response({"detail": get_token(request) and "ok"})


class SessionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        profile = get_or_create_profile(request.user)
        return Response(
            {
                "user": UserSerializer(request.user).data,
                "profile": UserProfileSerializer(profile).data,
            }
        )


class ProfileView(APIView):
    """The signed-in user's language/country/timezone preferences."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(UserProfileSerializer(get_or_create_profile(request.user)).data)

    def patch(self, request):
        serializer = UserProfileUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            profile = update_user_profile(
                user=request.user,
                country=data.get("country"),
                language=data.get("language"),
                timezone_name=data.get("timezone"),
                display_name=data.get("display_name"),
                search_preferences=data.get("search_preferences"),
            )
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(UserProfileSerializer(profile).data)


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AuthenticationThrottle]

    def post(self, request):
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            data = dict(serializer.validated_data)
            data["timezone_name"] = data.pop("timezone", "")
            user, verification_token = register_user(**data)
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        response = {
            "user": UserSerializer(user).data,
            "profile": UserProfileSerializer(user.profile).data,
        }
        if settings.DEBUG:
            response["verification_token"] = verification_token
        return Response(response, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AuthenticationThrottle]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            record_login_attempt(
                request=request,
                email=request.data.get("email", ""),
                user=None,
                succeeded=False,
                reason="invalid_credentials",
            )
            return Response(
                {"detail": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED
            )
        user = serializer.validated_data["user"]
        if getattr(user, "mfa_configuration", None) and user.mfa_configuration.is_confirmed:
            if not verify_totp(
                user=user, code=serializer.validated_data.get("mfa_code", "")
            ) and not use_recovery_code(
                user=user, code=serializer.validated_data.get("recovery_code", "")
            ):
                record_login_attempt(
                    request=request,
                    email=user.email,
                    user=user,
                    succeeded=False,
                    reason="invalid_mfa",
                )
                return Response(
                    {"detail": "A valid MFA code is required.", "code": "mfa_required"},
                    status=status.HTTP_401_UNAUTHORIZED,
                )
        authenticate_session(request=request, user=user)
        record_login_attempt(request=request, email=user.email, user=user, succeeded=True)
        return Response({"user": UserSerializer(user).data})


class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        revoke_session(request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PasswordResetRequestView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AuthenticationThrottle]

    def post(self, request):
        email = request.data.get("email", "")
        reset_token = create_password_reset(email=email)
        response = {"detail": "If an account exists, reset instructions have been sent."}
        if settings.DEBUG and reset_token:
            response["reset_token"] = reset_token
        return Response(response)


class PasswordResetConfirmView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AuthenticationThrottle]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            reset_password(**serializer.validated_data)
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)


class EmailVerificationView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AuthenticationThrottle]

    def post(self, request):
        serializer = TokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = verify_email(**serializer.validated_data)
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"user": UserSerializer(user).data})


class MFAEnrollmentView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        secret = begin_totp_enrollment(user=request.user)
        return Response(
            {
                "secret": secret,
                "otpauth_url": f"otpauth://totp/JusticeOS:{request.user.email}?secret={secret}&issuer=JusticeOS",
            }
        )


class MFAConfirmationView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = MFAConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            recovery_codes = confirm_totp_enrollment(user=request.user, **serializer.validated_data)
        except ValidationError as error:
            return Response({"detail": error.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"recovery_codes": recovery_codes})


class PasswordChangeView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AuthenticationThrottle]

    def post(self, request):
        from .services import change_password

        try:
            user = change_password(
                request=request,
                current_password=str(request.data.get("current_password", "")),
                new_password=str(request.data.get("new_password", "")),
            )
        except ValidationError as error:
            return Response(
                {"detail": " ".join(error.messages)}, status=status.HTTP_400_BAD_REQUEST
            )
        return Response({"user": UserSerializer(user).data})


class ResendVerificationThrottle(UserRateThrottle):
    scope = "email_verification_resend"
    rate = "5/hour"


class EmailVerificationResendView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ResendVerificationThrottle]

    def post(self, request):
        from .services import resend_email_verification

        token = resend_email_verification(user=request.user)
        response = {
            "detail": "A new confirmation link was sent."
            if token
            else "Your email address is already confirmed.",
            "is_email_verified": request.user.is_email_verified,
        }
        if settings.DEBUG and token:
            response["verification_token"] = token
        return Response(response)
