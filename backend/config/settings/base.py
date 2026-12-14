import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

from config.logging import build_logging

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR.parent / ".env")


def get_list(name: str, default: str = "") -> list[str]:
    return [value.strip() for value in os.getenv(name, default).split(",") if value.strip()]


ENVIRONMENT = os.getenv("DJANGO_ENVIRONMENT", "local")
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "unsafe-local-development-key")
DEBUG = False
ALLOWED_HOSTS = get_list("DJANGO_ALLOWED_HOSTS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django_filters",
    "rest_framework",
    "drf_spectacular",
    "corsheaders",
    "apps.common.apps.CommonConfig",
    "apps.accounts.apps.AccountsConfig",
    "apps.organizations.apps.OrganizationsConfig",
    "apps.professionals.apps.ProfessionalsConfig",
    "apps.clients.apps.ClientsConfig",
    "apps.jurisdictions.apps.JurisdictionsConfig",
    "apps.matters.apps.MattersConfig",
    "apps.documents.apps.DocumentsConfig",
    "apps.audit.apps.AuditConfig",
    "apps.ai.apps.AiConfig",
    "apps.court_prep.apps.CourtPrepConfig",
    "apps.portal.apps.PortalConfig",
    "apps.billing.apps.BillingConfig",
    "apps.attention.apps.AttentionConfig",
    "apps.scheduling.apps.SchedulingConfig",
    "apps.notifications.apps.NotificationsConfig",
    "apps.contracts.apps.ContractsConfig",
    "apps.verification.apps.VerificationConfig",
    "apps.insights.apps.InsightsConfig",
    "apps.staff.apps.StaffConfig",
]

MIDDLEWARE = [
    "config.middleware.RequestContextMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "config.middleware.SessionRevocationMiddleware",
    "config.middleware.TenantContextMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.getenv("MYSQL_DB", "JusticeOS"),
        "USER": os.getenv("MYSQL_USER", "root"),
        "PASSWORD": os.getenv("MYSQL_PASSWORD", ""),
        "HOST": os.getenv("MYSQL_HOST", "localhost"),
        "PORT": os.getenv("MYSQL_PORT", "3306"),
        "CONN_MAX_AGE": 60,
    }
}

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = os.getenv("DOCUMENT_STORAGE_ROOT", str(BASE_DIR / "media"))
# Per-file ceiling for document uploads (apps/documents/validation.py). Uploads above
# FILE_UPLOAD_MAX_MEMORY_SIZE (Django default 2.5 MB) are streamed to a temp file, not RAM.
DOCUMENT_MAX_UPLOAD_MB = int(os.getenv("DOCUMENT_MAX_UPLOAD_MB", "25"))
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "no-reply@justiceos.local")

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.LimitOffsetPagination",
    "PAGE_SIZE": 50,
}

REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"] = ["rest_framework.throttling.AnonRateThrottle"]
# General anonymous browsing (directory, reference data). One directory visit makes ~10 calls,
# so this must be generous; sensitive endpoints (login, inquiries, triage, matching, booking,
# payments, waitlist) keep their own much stricter throttles.
THROTTLE_RATES: dict[str, str] = {
    "anon": os.getenv("DRF_ANON_THROTTLE_RATE", "2000/hour"),
    "authentication": "10/minute",
}
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = THROTTLE_RATES

MFA_ENCRYPTION_KEY = os.getenv("MFA_ENCRYPTION_KEY", "")
if not MFA_ENCRYPTION_KEY:
    import base64
    import hashlib

    MFA_ENCRYPTION_KEY = base64.urlsafe_b64encode(
        hashlib.sha256(SECRET_KEY.encode()).digest()
    ).decode()

SPECTACULAR_SETTINGS = {
    "TITLE": "JusticeOS API",
    "VERSION": "v1",
    "SERVE_INCLUDE_SCHEMA": False,
}

CELERY_BROKER_URL = os.getenv(
    "CELERY_BROKER_URL", os.getenv("REDIS_URL", "redis://localhost:6379/0")
)
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", CELERY_BROKER_URL)
# Nothing in this codebase ever reads a task's AsyncResult back (no .get()/.state polling
# anywhere) — every task is dispatched fire-and-forget. Without this, Celery still opens a
# result-backend handshake on every .delay() call, so a Redis hiccup turns a successful,
# already-committed action (registration, document upload, ...) into a request-killing 500.
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 300
CELERY_TASK_SOFT_TIME_LIMIT = 270
CELERY_BEAT_SCHEDULE = {
    "dispatch-pending-outbox-events": {
        "task": "apps.common.tasks.dispatch_pending_outbox_events",
        "schedule": timedelta(seconds=60),
    },
    "dispatch-due-deadline-reminders": {
        "task": "apps.court_prep.tasks.dispatch_due_reminders",
        "schedule": timedelta(minutes=5),
    },
    "archive-stale-court-events": {
        "task": "apps.court_prep.tasks.archive_stale_court_events",
        "schedule": timedelta(hours=1),
    },
    "subscription-billing": {
        "task": "apps.billing.tasks.run_subscription_billing_task",
        "schedule": timedelta(hours=24),
    },
    "lawyer-verification-monitoring": {
        "task": "apps.verification.tasks.run_verification_monitoring",
        "schedule": timedelta(hours=24),
    },
}

# "null" (default) = deterministic no-op AI/embedding/search adapters, unchanged test behavior.
# "local" = a real, dependency-free local RAG pipeline (hashing embeddings + cosine similarity
# search + extractive generation) — no external vendor credentials required. See
# apps/ai/providers.py and docs/rag-production-plan.md.
# "anthropic" = local retrieval + Claude generation with native citations (apps/ai/claude.py);
# needs ANTHROPIC_API_KEY in the environment.
AI_PROVIDER_MODE = os.getenv("AI_PROVIDER_MODE", "null")
AI_MAX_CONTEXT_CHUNKS = int(os.getenv("AI_MAX_CONTEXT_CHUNKS", "12"))
AI_ANTHROPIC_MODEL = os.getenv("AI_ANTHROPIC_MODEL", "claude-opus-5-5")
AI_ANTHROPIC_EFFORT = os.getenv("AI_ANTHROPIC_EFFORT", "high")
AI_ANTHROPIC_MAX_TOKENS = int(os.getenv("AI_ANTHROPIC_MAX_TOKENS", "16000"))
AI_ANTHROPIC_TIMEOUT_SECONDS = float(os.getenv("AI_ANTHROPIC_TIMEOUT_SECONDS", "120"))
# Server-side refusal fallback (re-runs a declined request on a fallback model, same call).
AI_ANTHROPIC_TRIAGE_MODEL = os.getenv("AI_ANTHROPIC_TRIAGE_MODEL", "claude-sonnet-5-5")
AI_ANTHROPIC_TRIAGE_EFFORT = os.getenv("AI_ANTHROPIC_TRIAGE_EFFORT", "medium")
AI_ANTHROPIC_FALLBACKS = os.getenv("AI_ANTHROPIC_FALLBACKS", "true").lower() == "true"

LOGGING = build_logging(debug=DEBUG)

# Only intake templates reviewed by a qualified professional are shown to clients when true.
# Off in development (seeded templates are unreviewed); on by default in production.
INTAKE_REQUIRE_REVIEWED_TEMPLATES = (
    os.getenv("INTAKE_REQUIRE_REVIEWED_TEMPLATES", "false") == "true"
)

# Public address of the web app, used to build links in emails (set-password, invitations...).
# Lawyer verification (apps/verification). MFA is part of being a verified lawyer: it protects
# a verified account from takeover. ID images are deleted this many days after the decision.
VERIFICATION_REQUIRE_MFA = os.getenv("VERIFICATION_REQUIRE_MFA", "true").lower() == "true"
# Platform administrators must use two-factor authentication to add staff or change roles.
PLATFORM_ADMIN_REQUIRE_MFA = os.getenv("PLATFORM_ADMIN_REQUIRE_MFA", "true").lower() == "true"
VERIFICATION_EVIDENCE_RETENTION_DAYS = int(os.getenv("VERIFICATION_EVIDENCE_RETENTION_DAYS", "90"))
# Encrypts ID images and certificates at rest. Unset: derived from DJANGO_SECRET_KEY.
VERIFICATION_ENCRYPTION_KEY = os.getenv("VERIFICATION_ENCRYPTION_KEY", "")

FRONTEND_BASE_URL = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000").rstrip("/")
