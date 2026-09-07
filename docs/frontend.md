# Frontend Architecture

## Application Shape

Next.js with TypeScript strict mode is the web client. The frontend is divided into public pages, authenticated firm workspace, and client portal shell. It consumes documented REST contracts and never contains authoritative business or authorization logic.

```text
app/          routes, layouts, server boundaries
features/     domain-focused screens and state
components/   accessible reusable UI components
services/     typed API clients
types/        generated or hand-maintained API/domain types
hooks/        query and interaction hooks
```

## UX and State

TanStack Query owns remote caching and invalidation. React Hook Form plus Zod owns form validation and maps server errors to fields. Tailwind and shadcn/ui provide the design system primitives; Lucide provides familiar control icons. Recharts is reserved for later reporting, not dashboard decoration.

The visual language is calm enterprise legal software: deep navy, slate, warm white, muted gold, soft blue, and restrained semantic status colors. It supports light and dark modes, WCAG-conscious contrast, keyboard navigation, responsive dense work surfaces, skeleton states, and clear empty/error states.

## Security and Portal Boundary

Cookies are secure and HttpOnly; browser code does not persist auth tokens in local storage. CSRF and session behavior are server-enforced. Client portal routes use portal-specific services and types so internal content cannot surface accidentally through shared view models. Feature flags affect visible UI but every protected API validates the same condition server-side.

## Test Strategy

Component and feature tests cover forms, rendering states, and permission-driven UX. Playwright covers registration/onboarding, staff workspace workflows, client portal restrictions, responsive layouts, and accessibility-critical journeys. Browser tests do not replace backend authorization tests.