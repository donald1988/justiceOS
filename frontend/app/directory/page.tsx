"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Suspense, useState } from "react";
import { Eye, EyeOff, Lock, LogIn, Mail, MapPin, UserPlus, UserRound } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useSession } from "@/lib/session";
import { useI18n } from "@/lib/i18n";
import BookingPicker from "@/components/booking-picker";
import type { Jurisdiction, PracticeArea, ProfessionalType, PublicProfessional } from "@/lib/types";

type AuthMode = "signin" | "signup";

function InlineAuthForm({ onAuthenticated }: { onAuthenticated: () => void }) {
  const queryClient = useQueryClient();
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
          : "Something went wrong."
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="inline-auth">
      <p className="subtle">
        Create a free account to request a consultation — it takes a moment, and lets you
        track your requests.
      </p>
      <div className="auth-tabs">
        <button
          className={mode === "signup" ? "auth-tab active" : "auth-tab"}
          onClick={() => setMode("signup")}
          type="button"
        >
          Create account
        </button>
        <button
          className={mode === "signin" ? "auth-tab active" : "auth-tab"}
          onClick={() => setMode("signin")}
          type="button"
        >
          Sign in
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
                placeholder="First name"
                required
                value={firstName}
              />
            </div>
            <div className="input-group">
              <UserRound className="input-icon" size={16} aria-hidden="true" />
              <input
                className="text-input has-icon"
                onChange={(event) => setLastName(event.target.value)}
                placeholder="Last name"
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
            placeholder="Email"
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
            placeholder={mode === "signup" ? "Password (12+ characters)" : "Password"}
            required
            type={showPassword ? "text" : "password"}
            value={password}
          />
          <button
            aria-label={showPassword ? "Hide password" : "Show password"}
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
          {isSubmitting ? "Please wait..." : mode === "signup" ? "Create account & continue" : "Sign in & continue"}
        </button>
      </form>
    </div>
  );
}

function ConsultationForm({
  professional,
  defaultName,
  onSent,
}: {
  professional: PublicProfessional;
  defaultName: string;
  onSent: () => void;
}) {
  const [name, setName] = useState(defaultName);
  const [phone, setPhone] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSending, setIsSending] = useState(false);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setIsSending(true);
    try {
      await apiRequest(`/api/v1/professionals/directory/${professional.id}/inquiries/`, {
        method: "POST",
        body: { name, phone, message },
      });
      onSent();
    } catch (submitError) {
      setError(
        submitError instanceof ApiError
          ? formatApiErrorDetail(submitError.detail)
          : "Could not send your request."
      );
    } finally {
      setIsSending(false);
    }
  }

  return (
    <form className="simple-form" onSubmit={handleSubmit} style={{ padding: 0, marginTop: 8 }}>
      <input
        className="text-input"
        onChange={(event) => setName(event.target.value)}
        placeholder="Your name"
        required
        value={name}
      />
      <input className="text-input" placeholder="Phone (optional)" onChange={(event) => setPhone(event.target.value)} value={phone} />
      <textarea
        className="text-input"
        onChange={(event) => setMessage(event.target.value)}
        placeholder="Briefly describe your situation"
        required
        rows={3}
        value={message}
      />
      {error && <p className="field-error">{error}</p>}
      <button className="small-button primary" disabled={isSending} type="submit">
        {isSending ? "Sending..." : "Send request"}
      </button>
    </form>
  );
}

function DirectoryCard({ professional }: { professional: PublicProfessional }) {
  const sessionQuery = useSession();
  const { t, languageName } = useI18n();
  const [isOpen, setIsOpen] = useState(false);
  const [sent, setSent] = useState(false);

  const isAuthenticated = sessionQuery.isSuccess;
  const user = sessionQuery.data?.user;
  const defaultName = user ? `${user.first_name} ${user.last_name}`.trim() : "";

  return (
    <article className="feature-card">
      <h3>{professional.organization_name}</h3>
      <p className="subtle">
        {professional.display_title || professional.professional_type_name}
        {professional.years_of_experience ? ` · ${professional.years_of_experience} yrs` : ""}
      </p>
      {(professional.jurisdiction_name || professional.public_location) && (
        <p className="subtle">
          <MapPin size={13} aria-hidden="true" />{" "}
          {[professional.public_location, professional.jurisdiction_name].filter(Boolean).join(", ")}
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

      {isOpen && !sent && isAuthenticated && (
        <BookingPicker
          defaultName={defaultName}
          fallback={
            <ConsultationForm defaultName={defaultName} onSent={() => setSent(true)} professional={professional} />
          }
          professionalId={professional.id}
        />
      )}

      {sent && (
        <p className="field-error" style={{ color: "var(--green)" }}>
          Request sent — they will be in touch soon.
        </p>
      )}
    </article>
  );
}

export default function DirectoryPage() {
  return (
    <Suspense fallback={null}>
      <DirectoryPageContent />
    </Suspense>
  );
}

function DirectoryPageContent() {
  const searchParams = useSearchParams();
  const [practiceArea, setPracticeArea] = useState(searchParams.get("specialization") ?? "");
  const [professionalType, setProfessionalType] = useState(searchParams.get("category") ?? "");
  const [jurisdiction, setJurisdiction] = useState(searchParams.get("state") ?? "");
  const [query, setQuery] = useState(searchParams.get("q") ?? "");

  const practiceAreasQuery = useQuery({
    queryKey: ["public-practice-areas"],
    queryFn: () => apiRequest<PracticeArea[]>("/api/v1/professionals/practice-areas/"),
  });
  const professionalTypesQuery = useQuery({
    queryKey: ["public-professional-types"],
    queryFn: () => apiRequest<ProfessionalType[]>("/api/v1/professionals/types/"),
  });
  const jurisdictionsQuery = useQuery({
    queryKey: ["public-jurisdictions"],
    queryFn: () => apiRequest<Jurisdiction[]>("/api/v1/jurisdictions/"),
  });
  const states = jurisdictionsQuery.data?.filter((j) => j.parent && j.code !== "US-FED") ?? [];

  const directoryQuery = useQuery({
    queryKey: ["public-directory", practiceArea, professionalType, jurisdiction, query],
    queryFn: () => {
      const params = new URLSearchParams();
      if (practiceArea) params.set("practice_area", practiceArea);
      if (professionalType) params.set("professional_type", professionalType);
      if (jurisdiction) params.set("jurisdiction", jurisdiction);
      if (query) params.set("q", query);
      const search = params.toString();
      return apiRequest<PublicProfessional[]>(
        `/api/v1/professionals/directory/${search ? `?${search}` : ""}`
      );
    },
  });

  return (
    <main className="landing-shell">
      <header className="landing-header">
        <Link className="brand" href="/">
          <span className="brand-mark">J</span>
          <span>JusticeOS</span>
        </Link>
        <nav className="landing-nav">
          <Link href="/pricing">Pricing</Link>
          <Link href="/login">Sign in</Link>
          <Link className="new-button" href="/register">
            Create account
          </Link>
        </nav>
      </header>

      <section className="landing-section">
        <p className="eyebrow">Find a lawyer</p>
        <h2>Search firms and attorneys on JusticeOS.</h2>
        <p className="subtle">
          Browse lawyers and firms who have opted in to the public directory, by state,
          category, or specialization. Researching is free — creating a free account is only
          needed to request a consultation.
        </p>

        <div className="inline-form" style={{ marginTop: 20 }}>
          <select
            className="text-input"
            onChange={(event) => setJurisdiction(event.target.value)}
            value={jurisdiction}
          >
            <option value="">All states</option>
            {states.map((state) => (
              <option key={state.id} value={state.code}>
                {state.display_name}
              </option>
            ))}
          </select>
          <select
            className="text-input"
            onChange={(event) => setProfessionalType(event.target.value)}
            value={professionalType}
          >
            <option value="">All categories</option>
            {professionalTypesQuery.data?.map((type) => (
              <option key={type.id} value={type.code}>
                {type.display_name}
              </option>
            ))}
          </select>
          <select
            className="text-input"
            onChange={(event) => setPracticeArea(event.target.value)}
            value={practiceArea}
          >
            <option value="">All specializations</option>
            {practiceAreasQuery.data?.map((area) => (
              <option key={area.id} value={area.code}>
                {area.display_name}
              </option>
            ))}
          </select>
          <input
            className="text-input"
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search by firm name or city"
            value={query}
          />
        </div>

        <div className="feature-grid" style={{ marginTop: 28 }}>
          {directoryQuery.data?.length === 0 && (
            <p className="empty-state">No listings match your search yet.</p>
          )}
          {directoryQuery.data?.map((professional) => (
            <DirectoryCard key={professional.id} professional={professional} />
          ))}
        </div>
      </section>

      <footer className="landing-footer">
        <span>&copy; {new Date().getFullYear()} JusticeOS. All rights reserved.</span>
        <Link href="/pricing">Pricing</Link>
      </footer>
    </main>
  );
}
