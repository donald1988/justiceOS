"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { Suspense, useDeferredValue, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  BadgeCheck,
  Building2,
  CalendarCheck,
  Eye,
  EyeOff,
  Lock,
  LogIn,
  Mail,
  MapPin,
  UserPlus,
  UserRound,
  Video,
} from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useSession } from "@/lib/session";
import { useI18n } from "@/lib/i18n";
import BookingPicker from "@/components/booking-picker";
import IntakeForm from "@/components/intake-form";
import type {
  Firm,
  Jurisdiction,
  Paginated,
  ProfessionalType,
  PublicProfessional,
} from "@/lib/types";
import { PublicFooter, PublicHeader } from "@/components/public-chrome";
import LocationPicker from "@/components/location-picker";
import { useCountry } from "@/lib/geo";
import { usePracticeAreas } from "@/lib/reference";
import { useSearchContext } from "@/lib/search-context";
import { useHydrated } from "@/lib/use-hydrated";
import { deepestDivision, fromSearchParams, toSearchParams } from "@/lib/search-context-logic";

const PAGE_SIZE = 12;
const NO_LEVELS: string[] = [];

type AuthMode = "signin" | "signup";

function InlineAuthForm({ onAuthenticated }: { onAuthenticated: () => void }) {
  const queryClient = useQueryClient();
  const { t } = useI18n();
  const [mode, setMode] = useState<AuthMode>("signup");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setIsSubmitting(true);
    try {
      if (mode === "signup") {
        await apiRequest("/api/v1/auth/register/", {
          method: "POST",
          body: { email, password, first_name: firstName, last_name: lastName },
        });
      }
      await apiRequest("/api/v1/auth/login/", { method: "POST", body: { email, password } });
      await queryClient.invalidateQueries({ queryKey: ["session"] });
      onAuthenticated();
    } catch (submitError) {
      setError(
        submitError instanceof ApiError
          ? formatApiErrorDetail(submitError.detail)
          : t("dir.auth.failed")
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="inline-auth">
      <p className="subtle">{t("dir.auth.lead")}</p>
      <div className="auth-tabs">
        <button
          className={mode === "signup" ? "auth-tab active" : "auth-tab"}
          onClick={() => setMode("signup")}
          type="button"
        >
          {t("dir.auth.signup")}
        </button>
        <button
          className={mode === "signin" ? "auth-tab active" : "auth-tab"}
          onClick={() => setMode("signin")}
          type="button"
        >
          {t("dir.auth.signin")}
        </button>
      </div>
      <form className="simple-form" onSubmit={handleSubmit} style={{ padding: 0 }}>
        {mode === "signup" && (
          <div className="field-row">
            <div className="input-group">
              <UserRound className="input-icon" size={16} aria-hidden="true" />
              <input
                className="text-input has-icon"
                onChange={(event) => setFirstName(event.target.value)}
                placeholder={t("common.firstName")}
                required
                value={firstName}
              />
            </div>
            <div className="input-group">
              <UserRound className="input-icon" size={16} aria-hidden="true" />
              <input
                className="text-input has-icon"
                onChange={(event) => setLastName(event.target.value)}
                placeholder={t("common.lastName")}
                required
                value={lastName}
              />
            </div>
          </div>
        )}
        <div className="input-group">
          <Mail className="input-icon" size={16} aria-hidden="true" />
          <input
            className="text-input has-icon"
            onChange={(event) => setEmail(event.target.value)}
            placeholder={t("common.email")}
            required
            type="email"
            value={email}
          />
        </div>
        <div className="input-group">
          <Lock className="input-icon" size={16} aria-hidden="true" />
          <input
            className="text-input has-icon has-toggle"
            minLength={mode === "signup" ? 12 : undefined}
            onChange={(event) => setPassword(event.target.value)}
            placeholder={mode === "signup" ? t("dir.auth.passwordNew") : t("common.password")}
            required
            type={showPassword ? "text" : "password"}
            value={password}
          />
          <button
            aria-label={showPassword ? t("common.hidePassword") : t("common.showPassword")}
            className="input-toggle"
            onClick={() => setShowPassword((value) => !value)}
            tabIndex={-1}
            type="button"
          >
            {showPassword ? <EyeOff size={16} aria-hidden="true" /> : <Eye size={16} aria-hidden="true" />}
          </button>
        </div>
        {error && <p className="field-error">{error}</p>}
        <button className="small-button primary" disabled={isSubmitting} type="submit">
          {mode === "signup" ? <UserPlus size={14} aria-hidden="true" /> : <LogIn size={14} aria-hidden="true" />}{" "}
          {isSubmitting
            ? t("dir.auth.wait")
            : mode === "signup"
              ? t("dir.auth.signupContinue")
              : t("dir.auth.signinContinue")}
        </button>
      </form>
    </div>
  );
}

function DirectoryCard({
  professional,
  practiceArea,
  autoOpen = false,
}: {
  professional: PublicProfessional;
  practiceArea: string;
  /** Opened from "Request a consultation" on the matching page. */
  autoOpen?: boolean;
}) {
  const sessionQuery = useSession();
  const { t, languageName, countryName } = useI18n();
  const [isOpen, setIsOpen] = useState(autoOpen);
  const cardRef = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (autoOpen) cardRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [autoOpen]);
  const [sent, setSent] = useState(false);
  const [preferRequest, setPreferRequest] = useState(false);

  const isAuthenticated = sessionQuery.isSuccess;
  const user = sessionQuery.data?.user;
  const defaultName = user ? `${user.first_name} ${user.last_name}`.trim() : "";

  return (
    <article className={autoOpen ? "feature-card highlighted" : "feature-card"} ref={cardRef}>
      <div className="directory-card-head">
        <div>
          <h3>{professional.professional_name || professional.organization_name}</h3>
          {professional.professional_name && (
            <p className="subtle directory-firm">{professional.organization_name}</p>
          )}
        </div>
        <span className="trust-pills">
          {professional.accepts_online_booking && (
            <span className="trust-pill bookable" title={t("dir.onlineBookingHint")}>
              <CalendarCheck size={13} aria-hidden="true" /> {t("dir.onlineBooking")}
            </span>
          )}
          {professional.offers_virtual && (
            <span className="trust-pill">
              <Video size={13} aria-hidden="true" /> {t("firm.virtual")}
            </span>
          )}
          {!professional.is_local && (
            <span className="trust-pill serves">
              {professional.service_areas.some((area) => area.remote) ? t("firm.servesRemote") : t("firm.serves")}
            </span>
          )}
        </span>
      </div>
      {professional.is_verified ? (
        <p className="trust-line verified">
          <BadgeCheck size={14} aria-hidden="true" />
          {t("dir.verifiedBy")}{" "}
          {professional.verified_credentials
            .map((c) => `${c.credential_type_label}, ${c.jurisdiction_label}`)
            .join("; ")}
        </p>
      ) : (
        <p className="trust-line">{t("dir.notVerified")}</p>
      )}
      <p className="subtle">
        {professional.display_title || professional.professional_type_name}
        {professional.years_of_experience
          ? ` · ${t("dir.years", { count: professional.years_of_experience })}`
          : ""}
      </p>
      {(professional.city || professional.public_location) && (
        <p className="subtle">
          <MapPin size={13} aria-hidden="true" />{" "}
          {professional.city
            ? [professional.city.name, professional.city.path.at(-1)?.name, countryName(professional.city.country)]
                .filter(Boolean)
                .join(", ")
            : professional.public_location}
          {professional.offices.length > 1 &&
            ` · ${t("firm.moreOffices", { count: professional.offices.length - 1 })}`}
        </p>
      )}
      {professional.spoken_languages?.length > 0 && (
        <p className="subtle">{professional.spoken_languages.map(languageName).join(" · ")}</p>
      )}
      {professional.practice_areas.length > 0 && (
        <p className="subtle">{professional.practice_areas.join(", ")}</p>
      )}
      {professional.bio && <p>{professional.bio}</p>}

      {!isOpen && !sent && (
        <button className="small-button primary" onClick={() => setIsOpen(true)} type="button">
          {t("booking.book")}
        </button>
      )}

      {isOpen && !sent && !isAuthenticated && (
        <InlineAuthForm onAuthenticated={() => sessionQuery.refetch()} />
      )}

      {isOpen && !sent && isAuthenticated && (() => {
        const intake = (
          <IntakeForm
            country={professional.country ?? ""}
            defaultName={defaultName}
            defaultPracticeArea={practiceArea}
            onSent={() => setSent(true)}
            professionalId={professional.id}
          />
        );
        if (!professional.accepts_online_booking || preferRequest) {
          return (
            <>
              {intake}
              {professional.accepts_online_booking && (
                <button className="link-button" onClick={() => setPreferRequest(false)} type="button">
                  {t("dir.bookInstead")}
                </button>
              )}
            </>
          );
        }
        return (
          <>
            <BookingPicker defaultName={defaultName} fallback={intake} professionalId={professional.id} />
            <button className="link-button" onClick={() => setPreferRequest(true)} type="button">
              {t("dir.requestInstead")}
            </button>
          </>
        );
      })()}

      {sent && (
        <p className="field-error" style={{ color: "var(--green)" }}>
          {t("dir.sent")}
        </p>
      )}
    </article>
  );
}

function FirmCard({ firm }: { firm: Firm }) {
  const { t, languageName, countryName } = useI18n();
  const primary = firm.offices.find((office) => office.is_primary) ?? firm.offices[0];
  return (
    <article className="feature-card firm-card">
      <div className="directory-card-head">
        <div>
          <h3>
            <Building2 size={16} aria-hidden="true" /> {firm.name}
          </h3>
          {primary?.city && (
            <p className="subtle directory-firm">
              <MapPin size={13} aria-hidden="true" />{" "}
              {[primary.city.name, primary.city.path.at(-1)?.name, countryName(primary.city.country)]
                .filter(Boolean)
                .join(", ")}
              {firm.offices.length > 1 && ` · ${t("firm.moreOffices", { count: firm.offices.length - 1 })}`}
            </p>
          )}
        </div>
        {firm.accepts_online_booking && (
          <span className="trust-pill bookable">
            <CalendarCheck size={13} aria-hidden="true" /> {t("dir.onlineBooking")}
          </span>
        )}
      </div>
      <p className="subtle">
        {firm.team_count === 1 ? t("firm.teamOne") : t("firm.team", { count: firm.team_count })}
        {firm.verified_professionals > 0 && (
          <>
            {" · "}
            <BadgeCheck size={13} aria-hidden="true" /> {t("firm.verified", { count: firm.verified_professionals })}
          </>
        )}
      </p>
      {firm.practice_areas.length > 0 && <p className="subtle">{firm.practice_areas.slice(0, 6).join(", ")}</p>}
      {firm.languages.length > 0 && <p className="subtle">{firm.languages.map(languageName).join(" · ")}</p>}
      {firm.public_description && <p className="firm-blurb">{firm.public_description}</p>}
      <Link className="small-button primary" href={`/firms/${firm.id}`}>
        {t("firm.viewProfile")}
      </Link>
    </article>
  );
}

export default function DirectoryPage() {
  // Everything on this page depends on browser-only state (UI language, the shared search
  // context restored from storage or the URL, the session, cached reference data). Because the
  // Suspense boundary hydrates after those providers have already updated, rendering it during
  // hydration produced a server/client mismatch. Render it on the client only.
  // The header/footer don't depend on that state, so they always render: the page is never
  // blank while the client part starts (or if it fails to).
  const hydrated = useHydrated();
  return (
    <main className="landing-shell">
      <PublicHeader />
      <section className="landing-section">
        {hydrated ? (
          <Suspense fallback={<DirectoryLoading />}>
            <DirectoryPageContent />
          </Suspense>
        ) : (
          <DirectoryLoading />
        )}
      </section>
      <PublicFooter />
    </main>
  );
}

function DirectoryLoading() {
  const { t } = useI18n();
  return (
    <p aria-live="polite" className="empty-state">
      {t("dir.loading")}
    </p>
  );
}

function DirectoryPageContent() {
  const { t } = useI18n();
  const searchParams = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const { context, dispatch, save } = useSearchContext();
  const sessionQuery = useSession();
  const [saveState, setSaveState] = useState<"idle" | "saved" | "failed">("idle");
  const country = useCountry(context.country);
  const levels = country?.search_levels ?? NO_LEVELS;
  const practiceArea = context.practiceArea;
  // A division from a link is only meaningful if this country searches by divisions at all
  // (Cameroon searches by city directly), so a leftover one is ignored and then dropped.
  const pendingDivision = levels.length > 0 ? context.divisions.PENDING || "" : "";
  const division = deepestDivision(context, levels) || pendingDivision;
  const strayDivision = Boolean(country) && levels.length === 0 && Boolean(context.divisions.PENDING);
  useEffect(() => {
    if (strayDivision) dispatch({ type: "division", level: "", id: "", levels: [] });
  }, [strayDivision, dispatch]);
  const [professionalType, setProfessionalType] = useState(searchParams.get("category") ?? "");
  const [query, setQuery] = useState(searchParams.get("q") ?? "");
  // Read once: the URL is tidied up below, and the card to open arrives after that.
  const [openId] = useState(() => searchParams.get("open"));
  const [verifiedOnly, setVerifiedOnly] = useState(searchParams.get("verified") === "1");
  const [bookableOnly, setBookableOnly] = useState(searchParams.get("bookable") === "1");
  const [consultation, setConsultation] = useState(searchParams.get("consultation") ?? "");
  const [licensedIn, setLicensedIn] = useState(searchParams.get("licensed_in") ?? "");
  const mode = context.kind === "firms" ? "firms" : "lawyers";
  // Typing stays responsive; the search request follows the deferred value.
  const deferredQuery = useDeferredValue(query.trim());

  const practiceAreasQuery = usePracticeAreas(context.country);
  const jurisdictionsQuery = useQuery({
    queryKey: ["public-jurisdictions", context.country],
    queryFn: () => apiRequest<Jurisdiction[]>(`/api/v1/jurisdictions/?country=${context.country}`),
    enabled: Boolean(context.country),
  });
  const licensingJurisdictions = (jurisdictionsQuery.data ?? []).filter(
    (jurisdiction) => jurisdiction.level !== "SUPRANATIONAL"
  );
  const professionalTypesQuery = useQuery({
    queryKey: ["public-professional-types"],
    queryFn: () => apiRequest<ProfessionalType[]>("/api/v1/professionals/types/"),
  });

  // A shared or bookmarked link wins over the session context, once, on arrival. The legacy
  // ?state=TX form (home page before country support) maps to US + that state.
  const appliedUrl = useRef(false);
  useEffect(() => {
    if (appliedUrl.current) return;
    appliedUrl.current = true;
    const fromUrl = fromSearchParams(searchParams);
    const legacyState = searchParams.get("state");
    if (legacyState && !fromUrl.country) {
      fromUrl.country = "US";
      fromUrl.divisions = { PENDING: legacyState };
    }
    if (Object.keys(fromUrl).length > 0) {
      if (fromUrl.country) dispatch({ type: "country", country: fromUrl.country });
      dispatch({ type: "hydrate", state: fromUrl });
    }
  }, [searchParams, dispatch]);

  // Keep the URL shareable as filters change (no history entry per keystroke).
  useEffect(() => {
    if (!appliedUrl.current) return;
    const params = toSearchParams(context, levels);
    if (!params.get("division") && pendingDivision) params.set("division", pendingDivision);
    if (professionalType) params.set("category", professionalType);
    if (consultation) params.set("consultation", consultation);
    if (licensedIn) params.set("licensed_in", licensedIn);
    const next = params.toString();
    if (next !== searchParams.toString()) {
      router.replace(next ? `${pathname}?${next}` : pathname, { scroll: false });
    }
  }, [context, levels, pendingDivision, professionalType, consultation, licensedIn, pathname, router, searchParams]);

  // Switching country drops a licence filter that belongs to the previous country.
  const activeLicensedIn = licensingJurisdictions.some((j) => j.code === licensedIn) ? licensedIn : "";
  const directoryQuery = useInfiniteQuery<Paginated<PublicProfessional | Firm>>({
    queryKey: [
      "public-directory",
      mode,
      consultation,
      activeLicensedIn,
      context.country,
      division,
      context.city,
      practiceArea,
      professionalType,
      deferredQuery,
      verifiedOnly,
      bookableOnly,
    ],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(pageParam) });
      if (context.country) params.set("country", context.country);
      if (context.country && division) params.set("division", division);
      if (context.city) params.set("city", context.city);
      if (practiceArea) params.set("practice_area", practiceArea);
      if (professionalType) params.set("professional_type", professionalType);
      if (deferredQuery) params.set("q", deferredQuery);
      if (verifiedOnly) params.set("verified", "1");
      if (bookableOnly) params.set("bookable", "1");
      if (consultation) params.set("consultation", consultation);
      if (activeLicensedIn) params.set("licensed_in", activeLicensedIn);
      const endpoint = mode === "firms" ? "firms" : "directory";
      return apiRequest<Paginated<PublicProfessional | Firm>>(`/api/v1/professionals/${endpoint}/?${params}`);
    },
    getNextPageParam: (lastPage, pages) => {
      const loaded = pages.reduce((total, page) => total + page.results.length, 0);
      return lastPage.next && loaded < lastPage.count ? loaded : undefined;
    },
  });
  const results = directoryQuery.data?.pages.flatMap((page) => page.results) ?? [];
  const total = directoryQuery.data?.pages[0]?.count;

  function clearFilters() {
    dispatch({ type: "practiceArea", practiceArea: "" });
    if (context.country) dispatch({ type: "division", level: "", id: "", levels: [] });
    setProfessionalType("");
    setQuery("");
    setVerifiedOnly(false);
    setBookableOnly(false);
    setConsultation("");
    setLicensedIn("");
  }
  const hasFilters = Boolean(
    practiceArea || context.city || division || professionalType || query || verifiedOnly ||
      bookableOnly || consultation || licensedIn
  );

  return (
    <>
        <p className="eyebrow">{t("dir.eyebrow")}</p>
        <h2>{t("dir.title")}</h2>
        <p className="subtle">{t("dir.lead")}</p>

        <div className="mode-toggle" role="radiogroup" aria-label={t("firm.modeLabel")}>
          {(["lawyers", "firms"] as const).map((value) => (
            <button
              aria-checked={mode === value}
              className={mode === value ? "auth-tab active" : "auth-tab"}
              key={value}
              onClick={() => dispatch({ type: "kind", kind: value === "firms" ? "firms" : "all" })}
              role="radio"
              type="button"
            >
              {value === "firms" ? t("firm.modeFirms") : t("firm.modeLawyers")}
            </button>
          ))}
        </div>
        <LocationPicker />
        <div className="location-actions">
          <p className="subtle small-note">{t("loc.searchNote")}</p>
          {sessionQuery.isSuccess && (
            <button
              className="link-button"
              onClick={() =>
                save().then(
                  () => setSaveState("saved"),
                  () => setSaveState("failed")
                )
              }
              type="button"
            >
              {saveState === "saved" ? t("loc.saved") : t("loc.savePrefs")}
            </button>
          )}
          {saveState === "failed" && <span className="field-error">{t("loc.saveFailed")}</span>}
        </div>
        <div className="inline-form" style={{ marginTop: 12 }}>
          <select
            className="text-input"
            onChange={(event) => setProfessionalType(event.target.value)}
            value={professionalType}
          >
            <option value="">{t("dir.allCategories")}</option>
            {professionalTypesQuery.data?.map((type) => (
              <option key={type.id} value={type.code}>
                {type.display_name}
              </option>
            ))}
          </select>
          <select
            className="text-input"
            onChange={(event) => dispatch({ type: "practiceArea", practiceArea: event.target.value })}
            value={practiceArea}
          >
            <option value="">{t("dir.allSpecializations")}</option>
            {practiceAreasQuery.data?.map((area) => (
              <option key={area.id} value={area.code}>
                {area.display_name}
              </option>
            ))}
          </select>
          <select
            aria-label={t("firm.consultation")}
            className="text-input"
            onChange={(event) => setConsultation(event.target.value)}
            value={consultation}
          >
            <option value="">{t("firm.consultationAny")}</option>
            <option value="in_person">{t("firm.consultationInPerson")}</option>
            <option value="virtual">{t("firm.consultationVirtual")}</option>
          </select>
          {context.country && licensingJurisdictions.length > 0 && (
            <select
              aria-label={t("firm.licensedIn")}
              className="text-input"
              onChange={(event) => setLicensedIn(event.target.value)}
              title={t("firm.licensedHint")}
              value={activeLicensedIn}
            >
              <option value="">
                {t("firm.licensedIn")}: {t("firm.licensedAny")}
              </option>
              {licensingJurisdictions.map((jurisdiction) => (
                <option key={jurisdiction.id} value={jurisdiction.code}>
                  {t("firm.licensedIn")}: {jurisdiction.display_name}
                </option>
              ))}
            </select>
          )}
          <input
            className="text-input"
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t("dir.searchPlaceholder")}
            aria-label={t("dir.searchLabel")}
            value={query}
          />
        </div>
        <div className="directory-toggles">
          <label className="inline-check">
            <input
              checked={verifiedOnly}
              onChange={(event) => setVerifiedOnly(event.target.checked)}
              type="checkbox"
            />
            {t("dir.verifiedOnly")}
          </label>
          <label className="inline-check">
            <input
              checked={bookableOnly}
              onChange={(event) => setBookableOnly(event.target.checked)}
              type="checkbox"
            />
            {t("dir.bookableOnly")}
          </label>
          {total !== undefined && (
            <span className="subtle" aria-live="polite">
              {total === 1 ? t("dir.resultOne") : t("dir.resultMany", { count: total })}
            </span>
          )}
        </div>
        <p className="subtle small-note">{t("dir.listingNotice")}</p>

        <div className="feature-grid" style={{ marginTop: 28 }}>
          {directoryQuery.isError && (
            <p className="field-error">{t("dir.loadError")}</p>
          )}
          {directoryQuery.isSuccess && results.length === 0 && (
            <div className="empty-state">
              <p>{mode === "firms" ? t("firm.empty") : t("dir.empty")}</p>
              {hasFilters && (
                <button className="small-button" onClick={clearFilters} type="button">
                  {t("dir.clearFilters")}
                </button>
              )}
            </div>
          )}
          {mode === "firms"
            ? (results as Firm[]).map((firm) => <FirmCard firm={firm} key={firm.id} />)
            : (results as PublicProfessional[]).map((professional) => (
                <DirectoryCard
                  autoOpen={professional.id === openId}
                  key={professional.id}
                  practiceArea={practiceArea}
                  professional={professional}
                />
              ))}
        </div>
        {directoryQuery.hasNextPage && (
          <div className="directory-more">
            <button
              className="small-button"
              disabled={directoryQuery.isFetchingNextPage}
              onClick={() => directoryQuery.fetchNextPage()}
              type="button"
            >
              {directoryQuery.isFetchingNextPage ? t("dir.loading") : t("dir.showMore")}
            </button>
          </div>
        )}
    </>
  );
}
