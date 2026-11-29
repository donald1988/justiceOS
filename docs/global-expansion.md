# Global Expansion: Countries, Languages and Legal Systems

Companion to [internationalization.md](internationalization.md), [jurisdictions.md](jurisdictions.md) and [legal-packs.md](legal-packs.md).

## Principle

Country behaviour is **reference data, not code**. No business logic branches on a country code. Opening a country is an operator decision recorded in the Django admin (`Country.launch_status`), not a deploy.

## Reference data (`apps.jurisdictions`)

| Model | Purpose |
|---|---|
| `LegalSystem` | Common law, civil law, mixed/bijural, Islamic, customary. Drives defaults (e.g. which professions exist), never legal conclusions. |
| `Language` | BCP 47 primary subtag, native name, text direction, `is_ui_available` (the web app ships a reviewed translation). |
| `Country` | ISO 3166-1 alpha-2, region, legal system, official and default languages, ISO 4217 currency, calling code, default time zone, `data_region`, `launch_status`, supranational bodies (OHADA, CEMAC, UEMOA, ECOWAS, EAC, SADC, EU), local lawyer title and licensing authority. |
| `Jurisdiction` | Now linked to a `Country` with a `level` (national, federal, state…). Every seeded country has a national jurisdiction. |
| `CountryWaitlistEntry` | Demand signal for countries that are not open yet. |

Migration `jurisdictions/0005` seeds 5 legal systems, 35 languages and about 75 countries, including all 17 OHADA member states.

## Launch status lifecycle

| Status | Accounts | Workspaces | What the UI says |
|---|---|---|---|
| `AVAILABLE` | Yes | Yes | Fully supported, including local rules and deadlines |
| `BETA` | Yes | Yes | Practice tools work; local procedural rules, deadlines and templates are not validated |
| `WAITLIST` | Yes | No (HTTP 409 `country_not_available`) | Join the waitlist |

Seeded defaults are conservative:

- **AVAILABLE:** the US only, because it is the one validated legal pack.
- **BETA:** countries whose primary language the app already ships (English, French, Spanish). These are CA, MX, GB, IE, FR, BE, LU, CH, ES, CM, SN, CI, NG, GH, KE, ZA, AU and NZ.
- **WAITLIST:** everyone else.

### Checklist before moving a country to `AVAILABLE`

1. **Legal pack:** the country's legal pack is approved, covering rules, deadlines, templates and courts.
2. **Data storage:** the data-region decision is documented, and `Country.data_region` is set to an enabled region. Today every country stores data in `US`, and beta firms must be told this.
3. **Privacy:** privacy, retention and professional-secrecy rules have been reviewed with local counsel.
4. **Terminology:** professions are reviewed in `ProfessionalType` (`countries` / `legal_systems`), and practice-area translations are reviewed.
5. **Interface language:** a reviewed UI catalog exists in `frontend/lib/i18n/` for the country's primary language, and `Language.is_ui_available` is turned on.

## Who stores what

| Record | Fields |
|---|---|
| `UserProfile` | `country`, `language`, `locale` (e.g. `fr-CM`), `timezone`. Collected at registration; the timezone comes from the browser. |
| `Organization` | `country`, `default_language`, `working_languages` (bilingual firms), `currency_code`. `home_region` comes from the country's data region and is never taken from client input. |
| `LegalProfessional` | `preferred_language`, `spoken_languages` (directory filter `?language=fr`), and the national `default_jurisdiction`. |
| `Client` | `country` and `preferred_language`. Both default to the firm's values. |

## Country-specific professions

A `ProfessionalType` with no `countries` and no `legal_systems` is universal. Otherwise it is offered only where it exists:

| Profession | Offered in |
|---|---|
| Notary, Judicial Officer | Civil-law and mixed systems |
| Solicitor, Barrister | GB, IE, AU, NZ, HK |
| Advocate | East Africa, South Asia, Cameroon and similar |

The API refuses a profession that doesn't exist in the firm's country. `GET /api/v1/professionals/types/?country=CM` returns the right list, localized via `Accept-Language` or `?lang=`.

## Adding a UI language

1. Add a catalog to `frontend/lib/i18n/messages.ts` and `scheduling-messages.ts`. TypeScript enforces that every key is present.
2. Add the code to `UiLanguage`.
3. Turn on `Language.is_ui_available` in the admin.

Right-to-left languages already switch `<html dir>`.

## Public endpoints

- `GET /api/v1/jurisdictions/countries/?status=AVAILABLE,BETA&lang=fr`
- `GET /api/v1/jurisdictions/languages/?ui=1`
- `GET /api/v1/jurisdictions/?country=CM`
- `POST /api/v1/jurisdictions/waitlist/` (throttled; same response whether or not the email was already listed)
- `GET|PATCH /api/v1/auth/profile/` (signed in)
