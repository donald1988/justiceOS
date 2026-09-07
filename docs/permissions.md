# Authorization and Permission Matrix

## Evaluation Order

1. Authenticate user and resolve active organization membership.
2. Resolve resource through an organization-scoped selector.
3. Check explicit deny and ethical-wall restrictions.
4. Check matter/resource grants, then role permissions.
5. Apply classification, portal-sharing, expiration, and feature-flag restrictions.
6. Audit sensitive allow and deny decisions.

Explicit deny always wins. The API returns a generic resource-not-found or access-denied response without confirming the existence of inaccessible resources.

## Role Baseline

| Capability | Firm Owner/Admin | Lawyer | Paralegal/Assistant | Client | Platform Support |
|---|---|---|---|---|---|
| Manage organization | Yes | No | No | No | No |
| Create client/matter | Yes | Scoped grant | Scoped grant | No | No |
| View matter | Role plus matter access | Assigned/shared/owned | Assigned/shared | Participant-approved only | No default access |
| View internal note | Authorized | Authorized | Authorized by grant | Never | No default access |
| Upload document | Authorized | Authorized | Authorized | Shared workflow only | No |
| Download document | Authorized | Authorized | Authorized | Explicitly shared only | No default access |
| Change matter permissions | Yes | Owner/lead with grant | No | No | No |
| Emergency access | Approve/review | Request only | Request only | No | No automatic access |
| View audit logs | Security grant | Limited own activity | No | No | Scoped operational logs only |

This is a baseline, not a substitute for resource-level policy checks.

## Permission Namespaces

Permissions use stable verbs such as `organization.manage`, `user.invite`, `client.create`, `matter.assign`, `matter.permission_manage`, `document.upload`, `document.share`, `audit.view`, and `ai.approve`. Roles collect permissions; direct grants and denies are bounded, auditable exceptions.

## Matter Access

Matter roles include owner, lead attorney, assigned lawyer, staff collaborator, read-only collaborator, external counsel, and client. `MatterPermission`, `MatterAssignment`, `EthicalWallMembership`, `TemporaryAccessGrant`, and `EmergencyAccessRequest` are separate records so assignment does not silently defeat ethical walls or time limits.

## Client Portal

The portal has separate routes, selectors, serializers, and permissions under `/api/v1/client-portal/`. It never reuses internal response shapes by default. Every portal response is constrained by client identity, active portal access, matter participation, and explicit sharing/approval state.