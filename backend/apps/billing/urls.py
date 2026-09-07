from django.urls import path

from .views import OrganizationSubscriptionView, SubscriptionCancelView, SubscriptionPlanListView

urlpatterns = [
    path("plans/", SubscriptionPlanListView.as_view(), name="billing-plan-list"),
    path("subscription/", OrganizationSubscriptionView.as_view(), name="billing-subscription"),
    path(
        "subscription/cancel/",
        SubscriptionCancelView.as_view(),
        name="billing-subscription-cancel",
    ),
]
