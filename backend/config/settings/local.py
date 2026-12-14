import os

from .base import *
from .base import THROTTLE_RATES, build_logging, get_list

DEBUG = True
ALLOWED_HOSTS = get_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CORS_ALLOWED_ORIGINS = get_list(
    "CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
)
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = get_list(
    "CSRF_TRUSTED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
)
LOGGING = build_logging(debug=DEBUG)
# Every local request shares one IP (browser + scripts), so browsing is effectively unthrottled.
THROTTLE_RATES["anon"] = os.getenv("DRF_ANON_THROTTLE_RATE", "100000/hour")

# Test accounts sign in without an authenticator app locally; production always requires MFA
# for verified lawyers.
VERIFICATION_REQUIRE_MFA = os.getenv("VERIFICATION_REQUIRE_MFA", "false").lower() == "true"
PLATFORM_ADMIN_REQUIRE_MFA = os.getenv("PLATFORM_ADMIN_REQUIRE_MFA", "false").lower() == "true"
