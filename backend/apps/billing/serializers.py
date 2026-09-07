from rest_framework import serializers

from .models import OrganizationSubscription, SubscriptionPlan


class SubscriptionPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = [
            "code",
            "name",
            "description",
            "price_cents",
            "billing_interval",
            "seat_limit",
            "matter_limit",
            "sort_order",
        ]


class OrganizationSubscriptionSerializer(serializers.ModelSerializer):
    plan = SubscriptionPlanSerializer()

    class Meta:
        model = OrganizationSubscription
        fields = [
            "id",
            "plan",
            "status",
            "seats_purchased",
            "current_period_end",
            "canceled_at",
        ]


class SubscribeSerializer(serializers.Serializer):
    plan_code = serializers.CharField(max_length=32)
