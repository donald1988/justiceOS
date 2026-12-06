# Global Legal Discovery, Country-Aware Services & AI Matching — Audit and Plan

Date: 2026-11-29. Status: **plan for approval**. No code from this document has been implemented
yet. Statuses below come from the code and the dev database, not assumptions.

## 1. Current-state architecture (what this builds on)

```
Country (74, ISO-2) ─ legal_system, official/default languages, currency, timezone, data_region,
   │                   launch_status (AVAILABLE/BETA/WAITLIST), bar_authority, professional_title
   ├─ Jurisdiction (level SUPRANATIONAL/NATIONAL/FEDERAL/STATE/LOCAL, parent) — only US has
   │   sub-national rows (51 states + federal); every other country has 1 NATIONAL row
   └─ Organization.country ── LegalProfessional (one per user per org)
                                 ├─ default_jurisdiction → Jurisdiction   (one value)
                                 ├─ public_location  (free text!)          (one value)
                                 ├─ practice_areas → PracticeArea (global taxonomy, 19 codes,
                                 │      en/fr/es names + guides)
                                 ├─ spoken_languages → Language
                                 └─ credentials → ProfessionalCredential (jurisdiction FK + label,
                                        PENDING/VERIFIED/REJECTED, staff-reviewed)
ProfessionalType ─ countries / legal_systems mapping (country-specific types: NOTARY, SOLICITOR…)
DirectoryInquiry (structured intake, conflicts, AI triage) → Client → Matter (MatterJurisdiction
   with purpose PRIMARY/GOVERNING_LAW/COURT…) → Documents → SearchChunk (matter-scoped RAG)
SchedulingProfile / ConsultationBooking (Teams/Zoom/Meet/phone/in-person)
UI language: independent of country (I18nProvider + profile.language) ✓
```

## 2. Verified feature inventory

| # | Capability | Status | Evidence | Gap |
|---|---|---|---|---|
| 1 | Country catalog & launch control | Implemented | `jurisdictions.Country`, admin, `countries/` API | — |
| 1b | Geographic hierarchy below country | **Missing** (US only) | 51 `STATE` jurisdictions; no divisions/cities for CM, FR, CA… | Divisions + cities model, per-country hierarchy config |
| 2 | Lawyer directory | Implemented, US-centric UI | `PublicDirectoryListView` (country/language/area/type/jurisdiction/verified/bookable/q, paginated) | UI hard-codes a US "state" dropdown (`app/directory/page.tsx`, `find-a-lawyer-widget.tsx`, settings) |
| 3 | Law-firm directory | **Missing** | Only professionals are listed; firm name is a field | Firm search mode, firm profile, team |
| 4 | Professional profiles | Partial | bio, years, languages, title, practice areas, credentials | Photo, offices (multi-location), consultation fees, education/publications |
| 5 | Registration / auth | Implemented | country + language + timezone at sign-up | — |
| 6 | Client onboarding | Partial | inquiry → accept → client + portal | No client search-preference profile |
| 7 | Legal services taxonomy | Implemented (global only) | `PracticeArea` + guides en/fr/es | No country availability, no country terminology (e.g. *droit foncier* in OHADA states) |
| 8 | Client intake | Implemented, not jurisdiction-aware | `DirectoryInquiry` structured fields, notice, drafts | No matter jurisdiction, no country/service intake templates |
| 9 | Attorney matching | **Missing** | Triage suggests an area only | Eligibility layer + ranking + explanations |
| 10 | Consultation booking | Implemented | scheduling app, location choice | Eligibility not checked before booking |
| 11 | Client portal | Implemented | matters, documents, messages, invoices, notifications | — |
| 12 | Attorney dashboard | Implemented | dashboard, tasks, schedule, billing | No matching inbox |
| 13 | Legal knowledge base (public law) | **Missing** | RAG only over a matter's own documents | Public-source corpus with jurisdiction metadata |
| 14 | AI/RAG | Implemented (matter scope) | Claude citations, eval suite, triage | No jurisdiction metadata/filters; no "clarify jurisdiction" behavior |
| 15 | Multi-language | Implemented en/fr/es UI | catalogs typed; reference data localized | Server-generated text (emails, explanations) English |
| 16 | MySQL models | Consistent | UUID PKs, tenant indexes | City strings instead of stable IDs |
| 17 | APIs | Consistent DRF conventions | `/api/v1/...` | Need division/city/matching endpoints |
| 18 | Admin | Django admin | countries, credentials, inquiries | No geo dataset import, no matching rules |

## 3. Key design decisions

1. **Separate five concepts**, each with its own data — never inferred from one another:
   physical office location (`ProfessionalOffice.city`), service area (`ServiceArea`), legal
   authorization (VERIFIED `ProfessionalCredential` → `Jurisdiction`), matter jurisdiction
   (chosen in intake), and UI language (profile).
2. **Geography is data, not code.** `Country.search_hierarchy` (e.g. `["STATE","CITY"]` for US,
   `["CITY"]` for CM, `["DEPARTMENT","CITY"]` for FR, `["PROVINCE","CITY"]` for CA) + a single
   `AdministrativeDivision` tree. The full internal tree (CM regions→departments, FR
   regions→departments) is stored even when the UI skips levels.
3. **Reuse `Jurisdiction` for legal authority** (where law/licensing applies) and add
   `AdministrativeDivision`/`City` for *places*. A division can point to its legal
   `Jurisdiction` when they coincide (US states, CA provinces) — no duplication.
4. **Matching = deterministic gate, then ranking.** AI can reorder eligible candidates and
   explain; it can never add one.

## 4. Proposed database changes (all additive, MySQL, reversible)

| Table | Purpose | Notes |
|---|---|---|
| `jurisdictions_country` + `search_hierarchy` JSON, `division_label` translations | per-country UI hierarchy | data migration fills US/CM/FR/CA, defaults `["CITY"]` |
| `jurisdictions_administrativedivision` (id, country, parent, level, code, name, translations, legal_jurisdiction FK null) | states/provinces/regions/departments/districts | unique (country, code); index (country, parent, level) |
| `jurisdictions_city` (id, country, division FK, name, ascii_name, population, lat/lng, is_active) | stable city IDs; same name in different regions allowed | index (country, ascii_name), (division); seeded for launch countries only (top cities), importable from GeoNames CSV via management command |
| `professionals_professionaloffice` (professional or organization, city FK, address, is_primary, offers_in_person) | multiple offices without duplicating records | replaces free-text `public_location` for search; text kept for display/back-compat |
| `professionals_servicearea` (professional, country, division null, city null, remote_ok) | where services are offered | — |
| `professionals_practiceareacountry` (practice_area, country, is_available, local_name translations, intake_template FK) | country availability + terminology on the **one** global taxonomy | IDs/codes unchanged |
| `professionals_intaketemplate` (country null, practice_area null, version, questions JSON schema) | jurisdiction-aware questions | most-specific match wins (country+area → area → default) |
| `professionals_directoryinquiry` + `matter_country`, `matter_jurisdiction` FK, `city` FK, `answers` JSON, `template_version` | intake captures governing jurisdiction separately | nullable, back-compatible |
| `professionals_matchrequest` / `matchresult` (request context, eligible ids, excluded-with-reason, rank, explanation, model, created_at) | auditable matching | retention policy configurable |
| `ai_legalsource` / `ai_legalsourcechunk` (country, jurisdiction, practice area, document type, source URL, licence, published/retrieved_at, version) | public legal corpus, separate from tenant documents | never mixed with matter chunks in one query |
| `accounts_userprofile` + `search_preferences` JSON | saved country/city/area preferences (explicit save only) | — |

Each migration ships with: data validation (unique codes, parent in same country), tests, and
a no-op/delete reverse.

## 5. Shared country context

`SearchContext` (frontend, `lib/search-context.tsx`): `{country, divisions[], city, matterJurisdiction,
practiceArea, language, professionalKind}`, stored in `sessionStorage` for visitors, saved to
`profile.search_preferences` only on an explicit "Save my preferences". Rules: changing country
clears divisions/city/matter jurisdiction and any practice area unavailable in that country;
never changes the UI language; never writes residence or authorization. Consumers: home search,
directory, services, intake, matching, AI panel filters. Also mirrored in the URL
(`/directory?country=CM&city=…`) so links are shareable.

## 6. Dynamic search architecture

- `GET /api/v1/jurisdictions/countries/<code>/` → hierarchy config + localized level labels.
- `GET /api/v1/jurisdictions/divisions/?country=FR&level=DEPARTMENT&parent=…` (paginated).
- `GET /api/v1/jurisdictions/cities/?country=CM&division=…&q=dou` → autocomplete, max 20 rows;
  never a full city list.
- Directory gains `division`, `city`, `mode=professionals|firms`, `licensed_in`, `consultation=
  virtual|in_person` filters; matches offices *and* service areas; country-level search works
  with no city. New `GET /api/v1/professionals/firms/` (firm cards with office list and team
  count) reuses the same filters.
- UI: `<LocationPicker country>` renders the configured levels (US: State→City, CM: City,
  FR: Département→Ville, CA: Province→City) with accessible comboboxes.

## 7. Matching architecture

`POST /api/v1/professionals/match/` with `{country, matter_jurisdiction, city?, practice_area?,
description, language?, consultation?}` (authenticated, throttled).

- **Layer A (deterministic, SQL):** active listing; org active and country AVAILABLE/BETA;
  practice area offered; professional type allowed in that country/legal system; a VERIFIED,
  unexpired credential whose jurisdiction covers `matter_jurisdiction` (same jurisdiction or an
  ancestor that confers authority, configurable per country, e.g. national bar in CM/FR, state
  bar in US); not conflicted (name screen against the firm, using the same `conflicts.py` logic
  but only *yes/no*, never revealing the firm's data). Each exclusion recorded with a reason code.
- **Layer B (ranking):** deterministic score (area match, language, distance/same city,
  availability within 14 days, virtual option, experience) → optional Claude re-rank of the top
  N eligible candidates only, given *public profile fields* and the user's description, returning
  an order + one-sentence explanation per candidate via a strict JSON schema whose enum is the
  eligible id list (so it cannot invent anyone). Fallback to the deterministic order on any error.
- Results show "why recommended" and never display unverified credentials as verified.

## 8. Country-aware intake

Templates resolved by (country, practice area): e.g. US-TX family → county, children's state
of residence; CM family → civil vs customary marriage, regime matrimonial; FR family →
*régime matrimonial*, *juge aux affaires familiales*. Questions are JSON-schema driven
(conditional fields, multi-step), answers stored on the inquiry, reused by triage and matching so
nothing is asked twice. Requires a qualified lawyer per country to review question content
before launch (flagged in admin as "unreviewed").

## 9. Country-aware legal AI

- Public corpus (`LegalSource`) ingested only from sources whose licence permits it, with
  country/jurisdiction/practice-area/type metadata and retrieval date.
- Retrieval: tenant matter chunks (existing gate, unchanged) **plus**, when the user selected a
  matter jurisdiction, `LegalSource` chunks filtered to that jurisdiction and its ancestors
  (Texas → Texas + US federal; Cameroon → CM + OHADA). Location chosen for lawyer search is never
  used as the legal jurisdiction.
- If no jurisdiction is set and the question is jurisdiction-dependent, the assistant asks for
  it instead of answering (prompted + tested in the eval suite).
- Eval suite extended: jurisdiction filtering, refusal to cite absent authorities, cross-tenant
  leakage (existing), freshness metadata present.

## 10. Prioritized roadmap

| Phase | Scope | Size | Depends on |
|---|---|---|---|
| G1 | Divisions + cities models, hierarchy config, seed US/CA/FR/CM (+ import command), APIs with autocomplete | M | — |
| G2 | Shared SearchContext + LocationPicker; directory/widget/settings use it (removes US hard-coding); country-level search | M | G1 |
| G3 | Offices + service areas (multi-location), law-firm search mode and firm profile | M | G1 |
| G4 | Country availability/terminology for practice areas; services page filtered by country | S | G2 |
| G5 | Matching: Layer A eligibility + deterministic ranking + audit tables + UI; Layer B Claude re-rank | L | G3, G4 |
| G6 | Jurisdiction-aware intake templates + matter jurisdiction on inquiries and bookings | M | G4 |
| G7 | Legal-source corpus + jurisdiction-filtered retrieval + clarify-jurisdiction behavior + evals | L | G6 |
| G8 | Admin: dataset import, hierarchy config, matching rules, intake template review; localization of server-generated text | M | all |

Tests required by the brief map to phases: 1–6, 17 → G1/G2; 7–8 → G3; 9–10 → G5; 11 → G4;
12 → already covered + G2; 13 → G6; 14–15 → G7; 16 → existing + G7; 18 → full regression each
phase.

## 11. Risks, dependencies and acceptance criteria

- **Geographic data licensing:** GeoNames (CC BY 4.0) is suitable for cities; attribution
  required. Official division codes: INSEE (FR), Statistics Canada, INS Cameroon.
- **Legal review required before launch per country:** lawyer advertising/directory rules,
  who may practise where (cross-border, OHADA, Canadian inter-provincial mobility), intake
  question content, data-protection rules for intake data (GDPR for FR/EU; Cameroon's
  recent personal-data protection law; Canadian PIPEDA/Quebec Law 25 — to be confirmed by counsel), and whether AI ranking of
  lawyers is permitted.
- **Licensing of legal texts** for the public corpus — ingest only openly licensed sources.
- **Performance:** city autocomplete must stay indexed (`country, ascii_name` prefix);
  directory joins across offices/service areas need `distinct()` + indexes; measured with the
  existing performance-baseline test.
- **Acceptance (per phase):** the brief's Definition of Done, plus — no unverified credential ever
  shown as verified; no ineligible professional in match results (property-tested); country
  change never alters UI language; every migration reversible and tested on a copy of the dev DB.

## 12. Progress — phases G1 and G2 (2026-11-29)

Backend: 220 tests pass (14 new), ruff + mypy + migration check clean. Frontend: tsc, eslint,
11 new `node --test` logic tests (`npm test`, now also in CI) and `next build` pass.

**G1 — geography data and APIs (done)**
- `Country.search_levels` / `division_levels`; `AdministrativeDivision` (tree, optional link to
  a legal `Jurisdiction`) and `City` (stable ids, same-name cities distinct, accent-folded search).
- Seed (`jurisdictions/0007`): US 50 states + DC (linked to existing `US-XX` jurisdictions) and 138
  cities; Canada 13 provinces/territories with new `CA-XX` provincial jurisdictions (law societies
  license per province) and main cities; France 18 regions, 101 departments, 47 cities;
  Cameroon 10 regions, the departments of 17 main cities; main cities of the other demo countries.
- `GET jurisdictions/divisions/?country&level&parent`, `GET jurisdictions/cities/?country&division&q`
  (≤20 rows, prefix-then-substring, accent-insensitive), `GET jurisdictions/cities/<id>/`.
- `LegalProfessional.city` (place for search; `public_location` kept for display). Backfill linked
  358 of 358 existing listings. Profile edits reject a city outside the firm's country.
- Directory: `division` (id or code, includes descendants — a French region finds its
  departments' cities) and `city` filters; legacy US listings without a city still match their
  state; country-level search needs no city.
- `python manage.py import_geonames` loads any country's full city list from local GeoNames dumps
  (CC BY 4.0 — attribution "Geographic data © GeoNames" must be shown wherever imported data is
  displayed), adopting seeded rows instead of duplicating them.

**G2 — shared country context (done)**
- `lib/search-context-logic.ts` (pure, tested) + `SearchContextProvider`: country → divisions →
  city, practice area, kind. Changing country clears divisions, city and matter jurisdiction and
  never touches the interface language. Visitors: sessionStorage; signed-in users: explicit "Save as
  my default search" → `profile.search_preferences` (validated server-side; never changes the
  profile country or language). A shared link wins over stored preferences.
- `LocationPicker` renders each country's configured levels (US State → City, CA Province → City,
  FR Département → Ville, CM direct city) with an accessible city combobox.
- Directory, home search widget and Settings no longer hard-code US states. Settings offers the
  firm country's jurisdictions (states/provinces where licensing is sub-national, otherwise
  national) separately from the city.

**Not yet:** services/intake/AI consumers of the context (G4, G6, G7), multiple offices and firm
search (G3). Not verified in a browser — checked by build, lint and tests only.

## 13. Progress — phase G3: offices, service areas, law firms (2026-12-05)

Backend: 234 tests pass (14 new), ruff + mypy + migration check clean. Frontend: tsc, eslint,
`npm test` and `next build` pass. Not verified in a browser.

- **Offices** (`professionals.Office`) belong to the organization; `LegalProfessional.offices`
  links lawyers to the offices they work from, so a multi-office firm, and a lawyer in several
  cities, is one record each. There is one primary office per firm, and non-public offices are
  never shown or searched. Backfill `professionals/0016` created an office per firm city.
- **Service areas** (`ServiceArea`) say where a lawyer offers services (a city, a region or the
  whole country, optionally remote). They are separate from offices (where they are) and from
  credentials (where they are licensed). Area and country consistency is validated.
- **Directory** (`apps/professionals/directory.py`, shared by lawyers and firms):
  - Place filters match the primary city, public offices and service areas. Professionals
    physically there come first (`is_local`).
  - A country filter includes professionals offering services there from abroad.
  - `consultation=in_person|virtual`.
  - `licensed_in=<jurisdiction code>` counts only VERIFIED, unexpired credentials.
- **Law firms:** `GET professionals/firms/` (same filters; excludes solo practices) and
  `GET professionals/firms/<id>/` (public description, website, public offices, listed team only).
  A firm is public only while it has a listed lawyer.
- **Management:** `firm/profile/` and `firm/offices/` (editing requires `organization.manage`),
  `me/service-areas/`, and `office_ids` on `me/`.
- **UI:**
  - Directory: Lawyers / Law firms toggle, consultation and "licensed in" filters, and badges
    for "serves this area", video/phone and extra offices.
  - New `/firms/[id]` firm page.
  - Settings: firm profile and offices, service areas, and the offices each lawyer works from.
- **Demo:** 8 demo firms got a second office.

**Next:** G4, country availability and local terminology for legal services.

## 14. Progress — phase G4: country-aware legal services (2026-12-05)

Backend: 240 tests pass (6 new); frontend checks and build pass. Not verified in a browser.

- `PracticeAreaCountry` adds per-country availability (opt-out) and local names per language
  to the one global taxonomy. Codes never change. It is managed as an inline in the Django
  admin under Practice areas.
- Seeded terminology (`professionals/0018`) for US, Cameroon (fr/en, OHADA terms), France and
  Canada (en/fr, e.g. *droit criminel*). Nothing is hidden by default.
- Name resolution: the country's local term in the reader's language, then the generic
  translation, then English. `practice-areas/`, `services/` and `services/<code>/` accept
  `?country=`. Service counts include professionals based in or serving that country. Areas
  unavailable in a country disappear from these endpoints and return 404 for that country.
- Lawyer and firm cards show practice areas as named in the professional's country.
- UI: every practice-area dropdown follows the relevant country (directory and home search →
  selected country; intake → the lawyer's country; firm inquiry review → the firm's country;
  onboarding → the chosen country). Legal Services pages have a country selector and pass the
  country to the directory.

**Next:** G5, matching (eligibility layer, ranking and audit).

## 15. Progress — phase G5: lawyer matching (2026-12-05)

Backend: 253 tests pass (13 new), ruff + mypy + migration check clean; frontend checks and
build pass. Not verified in a browser.

- `POST professionals/match/` (signed-in, 20/hour) — `apps/professionals/matching.py`.
- **Layer A, eligibility (deterministic, never overridden):** the professional must be listed,
  their firm active and in an open country, offer the practice area, and have a professional
  type allowed in the country. They must hold a VERIFIED, unexpired credential covering the
  matter's jurisdiction:
  - `Country.licensing_scope` NATIONAL (default): a national admission covers the whole country.
  - SUBNATIONAL (US, CA): a state or provincial admission covers only that jurisdiction.
  - A federal matter accepts any state admission, flagged "court admission not verified".
  They must also be able to offer the requested consultation type and pass a name-based
  conflict check against the parties the client lists. Exclusions are returned and audited as
  counts per reason; the firm that failed the conflict check is never named.
- **Layer B, ranking:** a transparent score with a reason code per point (main area, language,
  same city / region / service area, online booking, video/phone, experience). In
  `AI_PROVIDER_MODE=anthropic`, Claude may re-order the top 10 and add a one-sentence note.
  The schema enum is the eligible ids, output is re-validated, and any error falls back to the
  deterministic order.
- If no practice area is given, it is suggested from the description by the local triage rules
  (no paid call).
- **Audit:** `MatchRequest` / `MatchResult` store the settings, counts, ranks and reasons. The
  description is not stored (only its length).
- **UI:** `/match` (also in the public navigation) takes the country, the governing
  jurisdiction (asked separately from location), city, issue, language, consultation type and
  other parties. It shows a no-relationship notice, results with "why recommended", an
  optional AI note and the exclusion summary, all in en/fr/es.
- **Dev data:** demo credentials were linked to their jurisdictions so matching returns demo
  results.

**Next:** G6, jurisdiction-aware intake templates and the matter jurisdiction on inquiries and
bookings.

## 16. Progress — phase G6: jurisdiction-aware intake (2026-12-06)

Backend: 261 tests pass (8 new); mypy, ruff and migration check clean. Frontend checks and build
pass. Not verified in a browser.

- **`IntakeTemplate`:** extra questions per (country, practice area), JSON-defined with types
  text/textarea/select/boolean/date/number, en/fr/es labels and `show_if` conditions.
  - Resolution is most specific first: country+area → area → country.
  - The schema is validated on save; a template must target something, and `show_if` may only
    reference earlier questions.
  - `reviewed` flags legal review; all seeds start unreviewed.
- **Seeds:** family law for the US (relationship, children, county, time in state, existing
  orders), Cameroon (civil/customary/religious marriage, matrimonial regime, monogamy/polygamy
  option, children, place of registration) and France (marriage/PACS/concubinage, marriage
  contract, agreement, children); employment and immigration for every country. The questions
  describe the client's situation only and never state a legal rule.
- **Inquiries** store `matter_jurisdiction`, the template and version used, and validated answers:
  - unknown ids are dropped and select values must be listed;
  - `required` applies only to questions currently shown, and hidden answers are discarded.
- **Bookings** record `matter_jurisdiction` too.
- **`GET professionals/intake-template/?country&practice_area`** (public, localized).
- **No re-asking:** the governing jurisdiction chosen on `/match` is kept in the search context and
  pre-fills the intake form and bookings; AI triage reads the jurisdiction and the answers.
- **UI:** the intake form shows the jurisdiction (when the country has more than one) and the
  template's questions with conditions, saved in the draft. The firm's inquiry review shows the
  jurisdiction and labelled answers.

**Before launch:** each template must be reviewed by a qualified professional of its country.

**Done in G7 (section 17):** legal-source corpus, jurisdiction-filtered retrieval and the clarify-jurisdiction
behaviour.

## 17. Progress — phase G7: country-aware legal AI (2026-12-06)

- **Supranational jurisdictions:** OHADA, EU, CEMAC, UEMOA, ECOWAS, EAC and SADC are now
  `SUPRANATIONAL` jurisdictions (migration `jurisdictions/0009`), linked to countries through
  `Country.supranational_bodies`. `applicable_jurisdictions()` returns a jurisdiction and the law
  above it: Texas → Texas + US; Cameroon → Cameroon + OHADA + CEMAC; France → France + EU.
- **Legal-source corpus** (`ai.LegalSource`, `ai.LegalSourceChunk`, migration `ai/0005`):
  public texts with jurisdiction, type, citation, language, publisher, official URL, licence,
  practice areas, effective date and **retrieval date**. Only licences in `ALLOWED_LICENCES`
  (public domain, CC0/CC-BY, Etalab 2.0, UK/Canada OGL, EU reuse; overridable with the
  `LEGAL_SOURCE_ALLOWED_LICENCES` setting) are accepted. Chunks are immutable: changed text
  creates new current chunks and keeps the old ones, so past citations still point at the text used.
- **Loading:** `manage.py import_legal_sources file.json [--dry-run]` (all-or-nothing, keyed on
  url + language) or the Django admin (re-indexes on save). **No real legal text is seeded**: the
  corpus must come from official open-data sources, reviewed per country before launch.
- **Retrieval:** `ask_matter_question` now resolves the governing jurisdiction (explicit choice →
  the matter's governing-law link → its single primary jurisdiction) and adds the best legal
  chunks of that jurisdiction and the law above it after the matter's authorized document chunks.
  No other jurisdiction's source is ever a candidate. The matter-document authorization gate is
  unchanged. Citations point at exactly one of a document chunk or a legal chunk (DB constraint).
- **Ask, don't guess:** with no governing jurisdiction, a question about the law itself (detected
  in English, French and Spanish) returns **409 `jurisdiction_required`** with the options, and no
  model is called. Factual questions about the matter's documents are answered as before. The
  Claude prompt states the governing jurisdiction (or "not specified"), labels public legal
  sources with their retrieval date, and forbids citing any authority not supplied.
- **API:** `POST ai/matters/<id>/ask/` takes `jurisdiction`; `GET ai/matters/<id>/jurisdiction/`
  returns the current governing law and the choices (the matter's country, else the firm's).
  Outputs include `jurisdiction_code/name`; legal citations include title, citation, URL,
  licence and `retrieved_at`.
- **UI:** the matter's AI panel has a "Governing law" selector. A 409 highlights it instead of
  showing an error. Answers show the governing law and the cited legal sources with their
  jurisdiction, type and retrieval date (en/fr/es).
- **Evaluation:** `run_rag_eval` adds a legal-source suite on a synthetic (not real-law) corpus:
  expected-source recall, out-of-jurisdiction chunks, clarification rate, false clarifications,
  freshness metadata and citations of absent authorities, all gated in CI
  (`apps/ai/tests/test_legal_sources.py`).

**Before launch:** for each country, counsel confirms the sources and licences, and the corpus is
loaded from the official publisher (e.g. Légifrance via Etalab, EUR-Lex, OHADA's official site,
state legislatures).

**Done in G8 (section 18):** admin tools and localization of server-generated text.

## 18. Progress — phase G8: admin tools and localized server text (2026-12-06)

Backend: 315 tests pass (35 new, including admin page smoke tests); ruff, mypy and the migration check are clean.

- **Localized emails** (`apps/common/emails.py`): all 12 transactional emails (verification,
  password reset, team invitation, invoice, inquiry received/accepted/declined, task assigned,
  booking confirmed/new/cancelled, deadline reminder) are defined once per language (en/fr/es)
  and sent in the recipient's profile language. Recipients known only by address get their
  account's language, else English. Dates, consultation types and urgency are localized too;
  people's own text (names, messages) is sent as written. A test checks every email exists in
  every language with the same placeholders. In-app notifications were already localized by the
  UI from `kind` + `params`.
- **Intake template review:** `reviewed_by`, `reviewed_at`, `review_notes`. Review is granted
  only through the admin action "Mark as reviewed by me", which is audited along with "Withdraw
  review". Changing a template's questions or target withdraws its review automatically.
  `INTAKE_REQUIRE_REVIEWED_TEMPLATES` (off in development, **on by default in production**) means
  clients only see reviewed questions.
- **Matching rules:** `MatchingWeights` per country, with a global row and built-in defaults, for
  every ranking factor plus the size of the Claude re-rank shortlist (0 turns AI off). Validated
  ranges; each `MatchRequest` stores the weights it used. Eligibility is deliberately **not**
  configurable: it is a legal safety rule.
- **Hierarchy configuration:** `Country.clean()` validates `division_levels` (known, unique),
  `search_levels` (a subset in the same order) and `supranational_bodies` (existing
  SUPRANATIONAL jurisdictions). The Country admin shows the licensing scope and a "Geography
  loaded" summary (divisions per level, cities, unconfigured levels). New admins for
  administrative divisions (with their legal jurisdiction) and cities.
- **Dataset import:** `import_geonames` (cities and divisions, `--dry-run`) and
  `import_legal_sources` cover the geography and legal-source datasets.

**Not localized yet:** API validation and error messages (English), and the Django admin (staff
only).
