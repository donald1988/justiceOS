import os

from .base import *
from .base import REST_FRAMEWORK, build_logging, get_list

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
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["anon"] = os.getenv(
    "DRF_ANON_THROTTLE_RATE", "100000/hour"
)
