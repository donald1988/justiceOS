"use client";

import Link from "next/link";
import { ArrowLeft, Eye, EyeOff, Lock, LogIn, Mail } from "lucide-react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { apiRequest, ApiError } from "@/lib/api-client";
import { useHydrated } from "@/lib/use-hydrated";
import { isUiLanguage, useI18n } from "@/lib/i18n";
import type { Membership, User, UserProfile } from "@/lib/types";
import { staffHome } from "@/lib/session";
import AuthBrandPanel from "@/components/auth-brand-panel";
import { LanguageSwitcher } from "@/components/region-fields";

export default function LoginPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { t, setLanguage } = useI18n();
  const [formError, setFormError] = useState<string | null>(null);
  const [showPassword, setShowPassword] = useState(false);
  // Starts false (matching SSR output) so the submit button stays disabled until this
  // component has hydrated. Otherwise a click or Enter press that lands before React
  // attaches onSubmit falls through to a native HTML form submission, which reloads the
  // page as a GET request with the password exposed in the URL query string.
  const isHydrated = useHydrated();

  const loginSchema = useMemo(
    () =>
      z.object({
        email: z.string().email(t("validation.email")),
        password: z.string().min(1, t("validation.passwordRequired")),
      }),
    [t]
  );
  type LoginForm = z.infer<typeof loginSchema>;

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({ resolver: zodResolver(loginSchema) });

  // Second step for accounts with two-factor authentication.
  const [mfaStep, setMfaStep] = useState(false);
  const [mfaCode, setMfaCode] = useState("");

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      const body = mfaStep
        ? { ...values, ...(/^\d{6}$/.test(mfaCode.trim()) ? { mfa_code: mfaCode.trim() } : { recovery_code: mfaCode.trim() }) }
        : values;
      const login = await apiRequest<{ user: { must_change_password?: boolean } }>("/api/v1/auth/login/", {
        method: "POST",
        body,
      });
      await queryClient.invalidateQueries({ queryKey: ["session"] });
      // Switch the interface to the user's saved language before landing in the app.
      const session = await apiRequest<{ user: User; profile?: UserProfile }>("/api/v1/auth/session/");
      if (isUiLanguage(session.profile?.language)) setLanguage(session.profile.language);
      const next = new URLSearchParams(window.location.search).get("next");
      const safeNext = next && next.startsWith("/") && !next.startsWith("//") ? next : null;
      if (login.user.must_change_password) {
        // An administrator set a temporary password: the person chooses their own first.
        router.push(`/account/password${safeNext ? `?next=${encodeURIComponent(safeNext)}` : ""}`);
        return;
      }
      if (safeNext) {
        router.push(safeNext);
        return;
      }
      // JusticeOS team members run the platform, so they start in the admin area.
      const platformHome = staffHome(session.user.platform_roles);
      if (platformHome) {
        router.push(platformHome);
        return;
      }
      // Portal-only users (client accounts) have no organization membership at all.
      const memberships = await apiRequest<Membership[]>("/api/v1/organizations/memberships/");
      // Firm owners and admins start on their workspace overview (people, reports, audit).
      const firmAdmin = memberships[0]?.permissions?.includes("audit.view");
      router.push(memberships.length === 0 ? "/portal" : firmAdmin ? "/admin" : "/dashboard");
    } catch (error) {
      if (error instanceof ApiError && error.code === "mfa_required") {
        if (mfaStep) setFormError(t("acct.mfa.wrongCode"));
        setMfaStep(true);
        return;
      }
      setFormError(error instanceof ApiError ? String(error.detail) : t("login.failed"));
    }
  });

  return (
    <main className="auth-split">
      <AuthBrandPanel copy={t("login.brandCopy")} heading={t("login.brandHeading")} />

      <div className="auth-form-panel">
        <div className="auth-form-inner">
          <div className="auth-topbar">
            <Link className="secondary-link auth-back-home" href="/">
              <ArrowLeft size={14} aria-hidden="true" /> {t("common.backHome")}
            </Link>
            <LanguageSwitcher />
          </div>

          <h1>{t("login.title")}</h1>
          <p className="subtle">{t("login.subtitle")}</p>

          <form onSubmit={onSubmit} noValidate>
            <label className="field-label" htmlFor="email">
              {t("common.email")}
            </label>
            <div className="input-group">
              <Mail className="input-icon" size={16} aria-hidden="true" />
              <input
                autoComplete="email"
                className="text-input has-icon"
                id="email"
                type="email"
                {...register("email")}
              />
            </div>
            {errors.email && <p className="field-error">{errors.email.message}</p>}

            <label className="field-label" htmlFor="password">
              {t("common.password")}
            </label>
            <div className="input-group">
              <Lock className="input-icon" size={16} aria-hidden="true" />
              <input
                autoComplete="current-password"
                className="text-input has-icon has-toggle"
                id="password"
                type={showPassword ? "text" : "password"}
                {...register("password")}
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
            {errors.password && <p className="field-error">{errors.password.message}</p>}
            <p className="auth-forgot">
              <Link href="/forgot-password">{t("acct.forgot.link")}</Link>
            </p>

            {mfaStep && (
              <>
                <label className="field-label" htmlFor="mfa-code">
                  {t("acct.mfa.codeLabel")}
                </label>
                <input
                  autoComplete="one-time-code"
                  autoFocus
                  className="text-input"
                  id="mfa-code"
                  inputMode="numeric"
                  maxLength={32}
                  onChange={(event) => setMfaCode(event.target.value)}
                  value={mfaCode}
                />
                <p className="subtle small-note">{t("acct.mfa.codeHint")}</p>
              </>
            )}

            {formError && <p className="field-error">{formError}</p>}

            <button className="new-button auth-submit" disabled={isSubmitting || !isHydrated} type="submit">
              <LogIn size={16} aria-hidden="true" /> {isSubmitting ? t("login.submitting") : t("login.submit")}
            </button>
          </form>

          <p className="auth-footer">
            {t("login.newHere")} <Link href="/register">{t("login.createAccount")}</Link>
          </p>
        </div>
      </div>
    </main>
  );
}
