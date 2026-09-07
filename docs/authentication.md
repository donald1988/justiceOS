# Authentication and Login Resolution

## Status

Session, credential, and MFA foundations are implemented (Phase 1B). The profession-aware resolution steps (professional profile, professional type, feature entitlements) are design-only until Phase 1C ships; see [professional-profile.md](professional-profile.md).

## Credential Storage

The custom `User` model (`apps.accounts.models.User`) authenticates by email, not username. Passwords are hashed with **Argon2id** (`Argon2PasswordHasher` first in `PASSWORD_HASHERS`), with PBKDF2/Scrypt hashers retained only so any pre-existing hash of that type can still verify and be transparently upgraded on next login. New passwords are always hashed with Argon2id.

## Verification and Recovery

`EmailVerificationToken` and `PasswordResetToken` store only a SHA-256 hash of the raw token, are single-use, and expire. `MFAConfiguration` stores an encrypted TOTP secret and confirmation state; `RecoveryCode` stores single-use hashed backup codes. None of these ever expose the raw secret/token/code after issuance.

## Sessions

Authentication uses secure, HttpOnly, `SameSite` server-side session cookies (ADR-002 in [architecture.md](architecture.md)), never browser-held JWTs or `localStorage` tokens. `UserSession` records session key, IP, user agent, and revocation timestamp so a session can be forcibly revoked; `SessionRevocationMiddleware` flushes the request session and treats the user as anonymous the moment its `UserSession` record is revoked or missing.

## Throttling and Suspicious Activity

`LoginAttempt` persists every attempt (success/failure, IP, user agent, failure reason) with a `is_suspicious` flag as a hook for future velocity/anomaly rules. DRF's `AnonRateThrottle` plus a dedicated `authentication` throttle scope (`10/minute`) bound brute-force attempts at the transport layer.

## Login Resolution Chain

On every authenticated request, the backend resolves context server-side; the frontend never supplies role, organization, or profession values that are trusted directly:

```text
Resolve User
    -> Resolve Organization (active membership from session, re-validated per request)
    -> Resolve Membership (must be active; organization must be active)
    -> Resolve Role (via membership)
    -> Resolve Professional Profile      [Phase 1C]
    -> Resolve Professional Type         [Phase 1C]
    -> Resolve Permissions (role + direct allow/deny, expiry-aware)
    -> Resolve Feature Entitlements      [Phase 1C+]
    -> Load Personalized Workspace
```

`TenantContextMiddleware` currently implements the User -> Organization -> Membership steps and attaches a `TenantScope` to the request; `apps.organizations.policies.has_permission` implements the Role/Permission steps. The Professional Profile/Type/Entitlement steps are additive lookups layered onto this same chain in Phase 1C — they never replace or bypass the membership/role/permission checks that already gate access.

## Cookie and CSRF Posture

Session cookies are `Secure`, `HttpOnly`, and `SameSite=Lax` in production (`production.py`); Django's CSRF middleware protects all mutating requests. Mobile or third-party integrations that need token-based auth are a separate, explicitly designed OAuth/OIDC flow, not an extension of the primary browser session model.
