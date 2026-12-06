"use client";

import Link from "next/link";
import { ArrowLeft, Eye, EyeOff, Lock, Mail, UserPlus, UserRound } from "lucide-react";
import { useRouter } from "next/navigation";
import { Controller, useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";

import { apiRequest, ApiError } from "@/lib/api-client";
import { useHydrated } from "@/lib/use-hydrated";
import { browserTimeZone, isUiLanguage, useI18n } from "@/lib/i18n";
import { useCountries } from "@/lib/reference";
import type { Country } from "@/lib/types";
import AuthBrandPanel from "@/components/auth-brand-panel";
import {
  CountryContext,
  CountrySelect,
  LanguageSwitcher,
  UiLanguageSelect,
} from "@/components/region-fields";

/** Best guess at the visitor's country from their browser locale, e.g. "fr-CM" -> "CM". */
function guessCountryCode(): string {
  if (typeof navigator === "undefined") return "";
  for (const tag of navigator.languages ?? [navigator.language]) {
    const region = tag?.split("-")[1];
    if (region && /^[A-Za-z]{2}$/.test(region)) return region.toUpperCase();
  }
  return "";
}

/** The interface language to suggest for a country: its default if the app ships it, else
 *  the first official language the app ships, else the current one. */
function suggestedLanguage(country: Country | undefined, current: string): string {
  if (!country) return current;
  const shipped = [country.default_language, ...country.official_languages].find(isUiLanguage);
  return shipped ?? current;
}

export default function RegisterPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { t, language, setLanguage } = useI18n();
  const countriesQuery = useCountries();
  const [formError, setFormError] = useState<string | null>(null);
  const [showPassword, setShowPassword] = useState(false);
  // Starts false (matching SSR output) so the submit button stays disabled until this
  // component has hydrated. Otherwise a click or Enter press that lands before React
  // attaches onSubmit falls through to a native HTML form submission, which reloads the
  // page as a GET request with the password exposed in the URL query string.
  const isHydrated = useHydrated();

  const registerSchema = useMemo(
    () =>
      z.object({
        first_name: z.string().min(1, t("validation.firstName")),
        last_name: z.string().min(1, t("validation.lastName")),
        email: z.string().email(t("validation.email")),
        password: z.string().min(12, t("validation.passwordLength")),
        country: z.string().length(2, t("validation.country")),
        language: z.string().min(2),
      }),
    [t]
  );
  type RegisterForm = z.infer<typeof registerSchema>;

  const {
    control,
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<RegisterForm>({
    resolver: zodResolver(registerSchema),
    defaultValues: { country: "", language },
  });

  const selectedCode = useWatch({ control, name: "country" });
  const selectedCountry = countriesQuery.data?.find((country) => country.code === selectedCode);

  // Pre-select the browser's country once the catalog loads (user can change it).
  useEffect(() => {
    if (!countriesQuery.data || selectedCode) return;
    const guess = guessCountryCode();
    if (countriesQuery.data.some((country) => country.code === guess)) {
      setValue("country", guess);
    }
  }, [countriesQuery.data, selectedCode, setValue]);

  // Keep the form's language in step with the header switcher.
  useEffect(() => {
    setValue("language", language);
  }, [language, setValue]);

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      await apiRequest("/api/v1/auth/register/", {
        method: "POST",
        body: { ...values, timezone: browserTimeZone() },
      });
      await apiRequest("/api/v1/auth/login/", {
        method: "POST",
        body: { email: values.email, password: values.password },
      });
      await queryClient.invalidateQueries({ queryKey: ["session"] });
      // Coming from an invitation link: go back to accept it instead of creating a firm.
      const next = new URLSearchParams(window.location.search).get("next");
      router.push(next && next.startsWith("/") && !next.startsWith("//") ? next : "/onboarding");
    } catch (error) {
      setFormError(error instanceof ApiError ? String(error.detail) : t("register.failed"));
    }
  });

  return (
    <main className="auth-split">
      <AuthBrandPanel copy={t("register.brandCopy")} heading={t("register.brandHeading")} />

      <div className="auth-form-panel">
        <div className="auth-form-inner">
          <div className="auth-topbar">
            <Link className="secondary-link auth-back-home" href="/">
              <ArrowLeft size={14} aria-hidden="true" /> {t("common.backHome")}
            </Link>
            <LanguageSwitcher />
          </div>

          <h1>{t("register.title")}</h1>
          <p className="subtle">{t("register.subtitle")}</p>

          <form onSubmit={onSubmit} noValidate>
            <div className="field-row">
              <div>
                <label className="field-label" htmlFor="first_name">
                  {t("common.firstName")}
                </label>
                <div className="input-group">
                  <UserRound className="input-icon" size={16} aria-hidden="true" />
                  <input
                    autoComplete="given-name"
                    className="text-input has-icon"
                    id="first_name"
                    {...register("first_name")}
                  />
                </div>
                {errors.first_name && <p className="field-error">{errors.first_name.message}</p>}
              </div>
              <div>
                <label className="field-label" htmlFor="last_name">
                  {t("common.lastName")}
                </label>
                <div className="input-group">
                  <UserRound className="input-icon" size={16} aria-hidden="true" />
                  <input
                    autoComplete="family-name"
                    className="text-input has-icon"
                    id="last_name"
                    {...register("last_name")}
                  />
                </div>
                {errors.last_name && <p className="field-error">{errors.last_name.message}</p>}
              </div>
            </div>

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

            <div className="field-row">
              <div>
                <label className="field-label" htmlFor="country">
                  {t("region.country")}
                </label>
                <Controller
                  control={control}
                  name="country"
                  render={({ field }) => (
                    <CountrySelect
                      id="country"
                      onChange={(code, country) => {
                        field.onChange(code);
                        const next = suggestedLanguage(country, language);
                        if (isUiLanguage(next)) setLanguage(next);
                      }}
                      value={field.value}
                    />
                  )}
                />
                {errors.country && <p className="field-error">{errors.country.message}</p>}
              </div>
              <div>
                <label className="field-label" htmlFor="language">
                  {t("region.interfaceLanguage")}
                </label>
                <UiLanguageSelect id="language" onChange={setLanguage} value={language} />
              </div>
            </div>
            <CountryContext country={selectedCountry} />

            <label className="field-label" htmlFor="password">
              {t("common.password")}
            </label>
            <div className="input-group">
              <Lock className="input-icon" size={16} aria-hidden="true" />
              <input
                autoComplete="new-password"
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

            {formError && <p className="field-error">{formError}</p>}

            <button className="new-button auth-submit" disabled={isSubmitting || !isHydrated} type="submit">
              <UserPlus size={16} aria-hidden="true" />{" "}
              {isSubmitting ? t("register.submitting") : t("register.submit")}
            </button>
          </form>

          <p className="auth-footer">
            {t("register.haveAccount")} <Link href="/login">{t("register.signIn")}</Link>
          </p>
        </div>
      </div>
    </main>
  );
}
