"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.shortcuts import redirect
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.contracts.urls import portal_urlpatterns as portal_contract_urls
from config.health import liveness, readiness

urlpatterns = [
    path("", lambda request: redirect("api-docs"), name="api-root"),
    path("admin/", admin.site.urls),
    path("health/live/", liveness, name="health-live"),
    path("health/ready/", readiness, name="health-ready"),
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/organizations/", include("apps.organizations.urls")),
    path("api/v1/professionals/", include("apps.professionals.urls")),
    path("api/v1/clients/", include("apps.clients.urls")),
    path("api/v1/jurisdictions/", include("apps.jurisdictions.urls")),
    path("api/v1/scheduling/", include("apps.scheduling.urls")),
    path("api/v1/matters/", include("apps.matters.urls")),
    path("api/v1/documents/", include("apps.documents.urls")),
    path("api/v1/audit-events/", include("apps.audit.urls")),
    path("api/v1/ai/", include("apps.ai.urls")),
    path("api/v1/court-prep/", include("apps.court_prep.urls")),
    path("api/v1/client-portal/contracts/", include(portal_contract_urls)),
    path("api/v1/client-portal/", include("apps.portal.urls")),
    path("api/v1/contracts/", include("apps.contracts.urls")),
    path("api/v1/billing/", include("apps.billing.urls")),
    path("api/v1/attention/", include("apps.attention.urls")),
    path("api/v1/notifications/", include("apps.notifications.urls")),
    path("api/v1/verification/", include("apps.verification.urls")),
    path("api/v1/insights/", include("apps.insights.urls")),
    path("api/v1/staff/", include("apps.staff.urls")),
]
