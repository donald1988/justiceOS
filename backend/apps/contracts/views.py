from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import FileResponse, HttpResponse
from rest_framework import permissions, status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.clients.models import Client
from apps.documents.services import content_disposition_header
from apps.documents.storage import get_storage_provider
from apps.matters.models import Matter
from apps.organizations.models import OrganizationMembership
from apps.organizations.policies import has_permission

from . import services
from .models import Contract, ContractSigner, ContractTemplate, FirmBranding
from .pdf import build_pdf
from .rendering import render_contract
from .serializers import (
    BrandingSerializer,
    ContractCreateSerializer,
    ContractDetailSerializer,
    ContractListSerializer,
    ContractTemplateSerializer,
    ContractUpdateSerializer,
    PortalContractSerializer,
    ReasonSerializer,
    SignSerializer,
    TemplateWriteSerializer,
)


class SigningThrottle(UserRateThrottle):
    scope = "contract_signing"
    rate = "60/hour"


def _request_meta(request) -> dict:
    forwarded_for = request.headers.get("X-Forwarded-For", "")
    ip = forwarded_for.split(",")[0].strip() if forwarded_for else request.META.get("REMOTE_ADDR")
    return {"ip": ip or None, "user_agent": request.headers.get("User-Agent", "")}


def _error(error: ValidationError) -> Response:
    if hasattr(error, "error_dict"):
        detail = " ".join(
            message for messages in error.message_dict.values() for message in messages
        )
    else:
        detail = " ".join(error.messages)
    return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)


def _membership(request, permission: str = "contract.manage"):
    scope = getattr(request, "tenant_scope", None)
    if scope is None:
        return None, Response(
            {"detail": "No active organization."}, status=status.HTTP_400_BAD_REQUEST
        )
    membership = (
        OrganizationMembership.objects.select_related("organization")
        .filter(id=scope.membership_id, user=request.user, is_active=True)
        .first()
    )
    if membership is None or not has_permission(membership=membership, permission_code=permission):
        return None, Response(
            {"detail": "Contract access denied."}, status=status.HTTP_403_FORBIDDEN
        )
    return membership, None


def _pdf_response(content: bytes, filename: str) -> HttpResponse:
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = content_disposition_header(filename)
    response["X-Content-Type-Options"] = "nosniff"
    return response


def _contract_pdf(contract: Contract) -> HttpResponse:
    if contract.status == Contract.Status.COMPLETED and contract.signed_pdf_key:
        with get_storage_provider().open(key=contract.signed_pdf_key) as handle:
            content = handle.read()
        return _pdf_response(content, f"{contract.title[:80]} - signed.pdf")
    rendered = (
        render_contract(contract) if contract.status == Contract.Status.DRAFT else contract.rendered
    )
    return _pdf_response(build_pdf(contract, rendered), f"{contract.title[:80]}.pdf")


def _logo_response(branding: FirmBranding | None):
    if branding is None or not branding.logo_key:
        return Response(status=status.HTTP_404_NOT_FOUND)
    handle = get_storage_provider().open(key=branding.logo_key)
    response = FileResponse(handle, content_type=branding.logo_content_type or "image/png")
    response["Cache-Control"] = "private, max-age=300"
    response["X-Content-Type-Options"] = "nosniff"
    return response


# --- templates ----------------------------------------------------------------------------------


def _visible_templates(organization_id):
    return ContractTemplate.objects.filter(
        Q(organization_id=organization_id) | Q(organization__isnull=True), is_active=True
    )


class TemplateListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership, error = _membership(request)
        if error:
            return error
        templates = _visible_templates(membership.organization_id)
        return Response(ContractTemplateSerializer(templates, many=True).data)

    def post(self, request):
        membership, error = _membership(request)
        if error:
            return error
        serializer = TemplateWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            template = services.save_template(
                organization=membership.organization,
                user=request.user,
                **serializer.validated_data,
            )
        except ValidationError as validation_error:
            return _error(validation_error)
        return Response(ContractTemplateSerializer(template).data, status=status.HTTP_201_CREATED)


class TemplateDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def _get(self, request, template_id):
        membership, error = _membership(request)
        if error:
            return None, None, error
        template = _visible_templates(membership.organization_id).filter(id=template_id).first()
        if template is None:
            return (
                None,
                None,
                Response({"detail": "Template not found."}, status=status.HTTP_404_NOT_FOUND),
            )
        return membership, template, None

    def get(self, request, template_id):
        _membership_row, template, error = self._get(request, template_id)
        return error or Response(ContractTemplateSerializer(template).data)

    def put(self, request, template_id):
        membership, template, error = self._get(request, template_id)
        if error:
            return error
        serializer = TemplateWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            template = services.save_template(
                organization=membership.organization,
                user=request.user,
                template=template,
                **serializer.validated_data,
            )
        except ValidationError as validation_error:
            return _error(validation_error)
        return Response(ContractTemplateSerializer(template).data)

    def delete(self, request, template_id):
        membership, template, error = self._get(request, template_id)
        if error:
            return error
        if template.organization_id != membership.organization_id:
            return Response(
                {"detail": "Starter templates can't be deleted."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        template.is_active = False
        template.save(update_fields=["is_active", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class TemplateCopyView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, template_id):
        membership, error = _membership(request)
        if error:
            return error
        template = _visible_templates(membership.organization_id).filter(id=template_id).first()
        if template is None:
            return Response({"detail": "Template not found."}, status=status.HTTP_404_NOT_FOUND)
        copy = services.copy_template(
            template=template, organization=membership.organization, user=request.user
        )
        return Response(ContractTemplateSerializer(copy).data, status=status.HTTP_201_CREATED)


# --- branding -----------------------------------------------------------------------------------


class BrandingView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership, error = _membership(request)
        if error:
            return error
        return Response(BrandingSerializer(services.branding_for(membership.organization)).data)

    def put(self, request):
        membership, error = _membership(request, "organization.manage")
        if error:
            return error
        try:
            branding = services.update_branding(
                organization=membership.organization,
                user=request.user,
                accent_color=request.data.get("accent_color"),
                letterhead=request.data.get("letterhead"),
                footer=request.data.get("footer"),
            )
        except ValidationError as validation_error:
            return _error(validation_error)
        return Response(BrandingSerializer(branding).data)


class BrandingLogoView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser]

    def get(self, request):
        membership, error = _membership(request)
        if error:
            return error
        return _logo_response(
            FirmBranding.objects.filter(organization_id=membership.organization_id).first()
        )

    def post(self, request):
        membership, error = _membership(request, "organization.manage")
        if error:
            return error
        upload = request.FILES.get("logo")
        if upload is None:
            return Response({"detail": "Choose an image."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            branding = services.set_logo(
                organization=membership.organization,
                user=request.user,
                content=upload.read(services.MAX_LOGO_BYTES + 1),
            )
        except ValidationError as validation_error:
            return _error(validation_error)
        return Response(BrandingSerializer(branding).data)

    def delete(self, request):
        membership, error = _membership(request, "organization.manage")
        if error:
            return error
        return Response(
            BrandingSerializer(services.remove_logo(organization=membership.organization)).data
        )


# --- contracts (firm) ---------------------------------------------------------------------------


def _contracts(membership):
    return Contract.objects.for_organization(membership.organization_id).select_related(
        "client", "matter", "organization", "organization__branding", "created_by"
    )


class ContractListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        membership, error = _membership(request)
        if error:
            return error
        contracts = _contracts(membership)
        if client_id := request.query_params.get("client"):
            contracts = contracts.filter(client_id=client_id)
        return Response(ContractListSerializer(contracts[:200], many=True).data)

    def post(self, request):
        membership, error = _membership(request)
        if error:
            return error
        serializer = ContractCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        organization_id = membership.organization_id
        client = Client.objects.for_organization(organization_id).filter(id=data["client_id"])
        template = _visible_templates(organization_id).filter(id=data["template_id"]).first()
        matter = (
            Matter.objects.filter(organization_id=organization_id, id=data["matter_id"]).first()
            if data.get("matter_id")
            else None
        )
        if not client.exists() or template is None or (data.get("matter_id") and matter is None):
            return Response(
                {"detail": "Client, matter or template not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            contract = services.create_contract(
                organization=membership.organization,
                client=client.get(),
                template=template,
                created_by=request.user,
                matter=matter,
                title=data.get("title", ""),
            )
        except ValidationError as validation_error:
            return _error(validation_error)
        contract = _contracts(membership).get(id=contract.id)
        return Response(
            ContractDetailSerializer(contract, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class ContractDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, contract_id):
        membership, error = _membership(request)
        if error:
            return error
        contract = _contracts(membership).filter(id=contract_id).first()
        if contract is None:
            return Response({"detail": "Contract not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(ContractDetailSerializer(contract, context={"request": request}).data)

    def put(self, request, contract_id):
        membership, error = _membership(request)
        if error:
            return error
        contract = _contracts(membership).filter(id=contract_id).first()
        if contract is None:
            return Response({"detail": "Contract not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = ContractUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            contract = services.update_draft(
                contract=contract, user=request.user, **serializer.validated_data
            )
        except ValidationError as validation_error:
            return _error(validation_error)
        return Response(ContractDetailSerializer(contract, context={"request": request}).data)


class ContractActionView(APIView):
    """POST /send/, /sign/ (the firm's countersignature) or /void/."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [SigningThrottle]

    def post(self, request, contract_id, action):
        membership, error = _membership(request)
        if error:
            return error
        contract = _contracts(membership).filter(id=contract_id).first()
        if contract is None:
            return Response({"detail": "Contract not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            if action == "send":
                days = request.data.get("expires_in_days", 30)
                days = int(days) if days not in (None, "") else None
                if days is not None and not 1 <= days <= 365:
                    raise ValidationError("Expiry must be between 1 and 365 days.")
                services.send_contract(
                    contract=contract, sent_by=request.user, expires_in_days=days
                )
            elif action == "sign":
                serializer = SignSerializer(data=request.data)
                serializer.is_valid(raise_exception=True)
                services.sign_contract(
                    contract=contract,
                    user=request.user,
                    role=ContractSigner.Role.FIRM,
                    request_meta=_request_meta(request),
                    **serializer.validated_data,
                )
            elif action == "void":
                serializer = ReasonSerializer(data=request.data)
                serializer.is_valid(raise_exception=True)
                services.void_contract(
                    contract=contract, user=request.user, **serializer.validated_data
                )
            else:
                return Response(status=status.HTTP_404_NOT_FOUND)
        except (ValidationError, ValueError) as validation_error:
            if isinstance(validation_error, ValueError):
                return Response(
                    {"detail": "Expiry must be a number of days."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return _error(validation_error)
        contract = _contracts(membership).get(id=contract.id)
        return Response(ContractDetailSerializer(contract, context={"request": request}).data)


class ContractPdfView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, contract_id):
        membership, error = _membership(request)
        if error:
            return error
        contract = _contracts(membership).filter(id=contract_id).first()
        if contract is None:
            return Response({"detail": "Contract not found."}, status=status.HTTP_404_NOT_FOUND)
        return _contract_pdf(contract)


# --- contracts (client portal) ------------------------------------------------------------------


def _signer_contracts(user):
    """Contracts this person was asked to sign as the client — never drafts."""
    return (
        Contract.objects.filter(signers__user=user, signers__role=ContractSigner.Role.CLIENT)
        .exclude(status=Contract.Status.DRAFT)
        .select_related("client", "matter", "organization", "organization__branding", "created_by")
        .distinct()
    )


class PortalContractListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(ContractListSerializer(_signer_contracts(request.user), many=True).data)


class PortalContractDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, contract_id):
        contract = _signer_contracts(request.user).filter(id=contract_id).first()
        if contract is None:
            return Response({"detail": "Contract not found."}, status=status.HTTP_404_NOT_FOUND)
        services.record_view(
            contract=contract, user=request.user, request_meta=_request_meta(request)
        )
        data = PortalContractSerializer(contract, context={"request": request}).data
        data["consent_text"] = services.CONSENT_TEXT.get(
            contract.language, services.CONSENT_TEXT["en"]
        )
        signer = services.signer_for(contract, request.user, ContractSigner.Role.CLIENT)
        data["my_status"] = signer.status if signer else None
        return Response(data)


class PortalContractActionView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [SigningThrottle]

    def post(self, request, contract_id, action):
        contract = _signer_contracts(request.user).filter(id=contract_id).first()
        if contract is None:
            return Response({"detail": "Contract not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            if action == "sign":
                serializer = SignSerializer(data=request.data)
                serializer.is_valid(raise_exception=True)
                services.sign_contract(
                    contract=contract,
                    user=request.user,
                    role=ContractSigner.Role.CLIENT,
                    request_meta=_request_meta(request),
                    **serializer.validated_data,
                )
            elif action == "decline":
                serializer = ReasonSerializer(data=request.data)
                serializer.is_valid(raise_exception=True)
                services.decline_contract(
                    contract=contract,
                    user=request.user,
                    request_meta=_request_meta(request),
                    **serializer.validated_data,
                )
            else:
                return Response(status=status.HTTP_404_NOT_FOUND)
        except ValidationError as validation_error:
            return _error(validation_error)
        contract = _signer_contracts(request.user).get(id=contract.id)
        return Response(PortalContractSerializer(contract, context={"request": request}).data)


class PortalContractPdfView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, contract_id):
        contract = _signer_contracts(request.user).filter(id=contract_id).first()
        if contract is None:
            return Response({"detail": "Contract not found."}, status=status.HTTP_404_NOT_FOUND)
        return _contract_pdf(contract)


class PortalContractLogoView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, contract_id):
        contract = _signer_contracts(request.user).filter(id=contract_id).first()
        if contract is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        return _logo_response(
            FirmBranding.objects.filter(organization_id=contract.organization_id).first()
        )
