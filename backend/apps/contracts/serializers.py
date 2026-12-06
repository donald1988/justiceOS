from rest_framework import serializers

from .models import Contract, ContractEvent, ContractSigner, ContractTemplate, FirmBranding
from .rendering import BUILTIN_VARIABLES, render_contract


class ContractTemplateSerializer(serializers.ModelSerializer):
    is_starter = serializers.SerializerMethodField()

    class Meta:
        model = ContractTemplate
        fields = (
            "id",
            "name",
            "description",
            "language",
            "sections",
            "variables",
            "is_starter",
            "updated_at",
        )
        read_only_fields = ("id", "is_starter", "updated_at")

    def get_is_starter(self, template: ContractTemplate) -> bool:
        return template.organization_id is None


class TemplateWriteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=128)
    description = serializers.CharField(max_length=255, required=False, allow_blank=True)
    language = serializers.ChoiceField(choices=["en", "fr", "es"], required=False)
    sections = serializers.ListField(child=serializers.DictField(), max_length=60)
    variables = serializers.ListField(child=serializers.DictField(), required=False, max_length=60)


class BrandingSerializer(serializers.ModelSerializer):
    has_logo = serializers.SerializerMethodField()
    firm_name = serializers.CharField(source="organization.name", read_only=True)

    class Meta:
        model = FirmBranding
        fields = ("firm_name", "accent_color", "letterhead", "footer", "has_logo", "updated_at")
        read_only_fields = ("firm_name", "has_logo", "updated_at")

    def get_has_logo(self, branding: FirmBranding) -> bool:
        return bool(branding.logo_key)


class SignerSerializer(serializers.ModelSerializer):
    is_me = serializers.SerializerMethodField()

    class Meta:
        model = ContractSigner
        fields = (
            "id",
            "role",
            "name",
            "status",
            "signed_at",
            "typed_name",
            "decline_reason",
            "is_me",
        )
        read_only_fields = fields

    def get_is_me(self, signer: ContractSigner) -> bool:
        request = self.context.get("request")
        return bool(request and request.user.is_authenticated and signer.user_id == request.user.id)


class EventSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContractEvent
        fields = ("kind", "actor_name", "created_at")
        read_only_fields = fields


class ContractListSerializer(serializers.ModelSerializer):
    client_name = serializers.CharField(source="client.display_name", read_only=True)
    matter_title = serializers.CharField(source="matter.title", read_only=True, default=None)
    firm_name = serializers.CharField(source="organization.name", read_only=True)

    class Meta:
        model = Contract
        fields = (
            "id",
            "title",
            "status",
            "client",
            "client_name",
            "matter",
            "matter_title",
            "firm_name",
            "language",
            "sent_at",
            "completed_at",
            "updated_at",
        )
        read_only_fields = fields


class ContractDetailSerializer(ContractListSerializer):
    """Draft: editable sections + live preview. Sent or later: the frozen text that was signed."""

    preview = serializers.SerializerMethodField()
    signers = SignerSerializer(many=True, read_only=True)
    events = EventSerializer(many=True, read_only=True)
    branding = serializers.SerializerMethodField()
    builtin_variables = serializers.SerializerMethodField()

    class Meta(ContractListSerializer.Meta):
        fields = (
            *ContractListSerializer.Meta.fields,
            "sections",
            "variables",
            "values",
            "content_hash",
            "expires_at",
            "status_reason",
            "preview",
            "signers",
            "events",
            "branding",
            "builtin_variables",
        )
        read_only_fields = fields

    def get_preview(self, contract: Contract) -> dict:
        if contract.status == Contract.Status.DRAFT:
            return render_contract(contract)
        return {**contract.rendered, "missing": []}

    def get_branding(self, contract: Contract) -> dict:
        branding = getattr(contract.organization, "branding", None)
        return {
            "accent_color": branding.accent_color if branding else "#1F3A5F",
            "letterhead": branding.letterhead if branding else "",
            "footer": branding.footer if branding else "",
            "has_logo": bool(branding and branding.logo_key),
        }

    def get_builtin_variables(self, contract: Contract) -> list[dict]:
        return [
            {"key": key, "label": labels.get(contract.language, labels["en"])}
            for key, labels in BUILTIN_VARIABLES.items()
        ]


class PortalContractSerializer(ContractDetailSerializer):
    """What a signer sees: never the draft fields or the firm's private notes."""

    class Meta(ContractListSerializer.Meta):
        fields = (
            *ContractListSerializer.Meta.fields,
            "content_hash",
            "expires_at",
            "preview",
            "signers",
            "branding",
        )
        read_only_fields = fields


class ContractCreateSerializer(serializers.Serializer):
    template_id = serializers.UUIDField()
    client_id = serializers.UUIDField()
    matter_id = serializers.UUIDField(required=False, allow_null=True)
    title = serializers.CharField(max_length=255, required=False, allow_blank=True)


class ContractUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255, required=False)
    language = serializers.ChoiceField(choices=["en", "fr", "es"], required=False)
    sections = serializers.ListField(child=serializers.DictField(), required=False, max_length=60)
    variables = serializers.ListField(child=serializers.DictField(), required=False, max_length=60)
    values = serializers.DictField(required=False)


class SignSerializer(serializers.Serializer):
    typed_name = serializers.CharField(max_length=255)
    consent = serializers.BooleanField()
    signature_image = serializers.CharField(required=False, allow_blank=True, max_length=300_000)


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
