import os

from .base import *
from .base import build_logging, get_list

DEBUG = False
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
for required_setting in ("MYSQL_PASSWORD", "REDIS_URL", "MFA_ENCRYPTION_KEY"):
    if not os.getenv(required_setting):
        raise RuntimeError(f"{required_setting} must be configured in production.")

ALLOWED_HOSTS = get_list("DJANGO_ALLOWED_HOSTS")
if not ALLOWED_HOSTS:
    raise RuntimeError("DJANGO_ALLOWED_HOSTS must be configured in production.")

CSRF_COOKIE_SECURE = True
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
LOGGING = build_logging(debug=False)

# Clients only see intake questions a qualified professional has reviewed (see the admin).
INTAKE_REQUIRE_REVIEWED_TEMPLATES = os.getenv("INTAKE_REQUIRE_REVIEWED_TEMPLATES", "true") == "true"

# Never relaxed in production: a verified lawyer's account must have MFA.
VERIFICATION_REQUIRE_MFA = True
PLATFORM_ADMIN_REQUIRE_MFA = True
