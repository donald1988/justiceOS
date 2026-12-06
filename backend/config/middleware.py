from collections.abc import Callable
from uuid import UUID, uuid4

from django.contrib.auth.models import AnonymousUser
from django.http import HttpRequest, HttpResponseBase

from apps.common.tenancy import TenantScope
from config.logging import correlation_id_context, request_id_context


def _request_identifier(value: str | None) -> str:
    if value:
        try:
            return str(UUID(value))
        except ValueError:
            pass
    return str(uuid4())


class RequestContextMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponseBase]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        request_id = _request_identifier(request.headers.get("X-Request-ID"))
        correlation_id = _request_identifier(request.headers.get("X-Correlation-ID"))
        request.request_id = request_id
        request.correlation_id = correlation_id
        request_token = request_id_context.set(request_id)
        correlation_token = correlation_id_context.set(correlation_id)
        try:
            response = self.get_response(request)
        finally:
            request_id_context.reset(request_token)
            correlation_id_context.reset(correlation_token)
        response["X-Request-ID"] = request_id
        response["X-Correlation-ID"] = correlation_id
        return response


class TenantContextMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponseBase]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        request.tenant_scope = None
        if request.user.is_authenticated:
            active_organization_id = request.session.get("active_organization_id")
            if active_organization_id:
                from apps.organizations.models import OrganizationMembership

                membership = (
                    OrganizationMembership.objects.select_related("organization")
                    .filter(
                        id=request.session.get("active_membership_id"),
                        organization_id=active_organization_id,
                        user=request.user,
                        is_active=True,
                        organization__is_active=True,
                    )
                    .first()
                )
                mfa_missing = False
                if membership and membership.organization.require_mfa:
                    from apps.organizations.firm_admin import user_has_mfa

                    # The firm's 2FA policy applies to every request, not just at sign-in.
                    mfa_missing = not user_has_mfa(request.user)
                if membership and not mfa_missing:
                    request.tenant_scope = TenantScope(
                        organization_id=membership.organization_id,
                        membership_id=membership.id,
                        user_id=request.user.id,
                    )
        return self.get_response(request)


class SessionRevocationMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponseBase]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        if request.user.is_authenticated and request.session.session_key:
            from apps.accounts.models import UserSession

            session = UserSession.objects.filter(
                session_key=request.session.session_key, user=request.user
            ).first()
            if session is None or session.revoked_at is not None:
                request.session.flush()
                request.user = AnonymousUser()
        return self.get_response(request)
