"use client";

import Link from "next/link";
import { ArrowLeft, Eye, EyeOff, Lock, LogIn, Mail } from "lucide-react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { apiRequest, ApiError } from "@/lib/api-client";
import type { Membership } from "@/lib/types";
import AuthBrandPanel from "@/components/auth-brand-panel";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(1, "Password is required."),
});

type LoginForm = z.infer<typeof loginSchema>;

export default function LoginPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [formError, setFormError] = useState<string | null>(null);
  const [showPassword, setShowPassword] = useState(false);
  // Starts false (matching SSR output) so the submit button stays disabled until this
  // component has hydrated. Otherwise a click or Enter press that lands before React
  // attaches onSubmit falls through to a native HTML form submission, which reloads the
  // page as a GET request with the password exposed in the URL query string.
  const [isHydrated, setIsHydrated] = useState(false);
  useEffect(() => {
    setIsHydrated(true);
  }, []);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({ resolver: zodResolver(loginSchema) });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      await apiRequest("/api/v1/auth/login/", { method: "POST", body: values });
      await queryClient.invalidateQueries({ queryKey: ["session"] });
      // Portal-only users (client accounts) have no organization membership at all.
      const memberships = await apiRequest<Membership[]>("/api/v1/organizations/memberships/");
      router.push(memberships.length > 0 ? "/dashboard" : "/portal");
    } catch (error) {
      setFormError(error instanceof ApiError ? String(error.detail) : "Sign in failed.");
    }
  });

  return (
    <main className="auth-split">
      <AuthBrandPanel
        copy="Sign back in to pick up right where you left off — matters, clients, and deadlines, all in one place."
        heading="The workspace that remembers how you practice law."
      />

      <div className="auth-form-panel">
        <div className="auth-form-inner">
          <Link className="secondary-link auth-back-home" href="/">
            <ArrowLeft size={14} aria-hidden="true" /> Back to home
          </Link>

          <h1>Welcome back</h1>
          <p className="subtle">Sign in to your workspace.</p>

          <form onSubmit={onSubmit} noValidate>
            <label className="field-label" htmlFor="email">
              Email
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
              Password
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
                aria-label={showPassword ? "Hide password" : "Show password"}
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
              <LogIn size={16} aria-hidden="true" /> {isSubmitting ? "Signing in..." : "Sign in"}
            </button>
          </form>

          <p className="auth-footer">
            New to JusticeOS? <Link href="/register">Create account</Link>
          </p>
        </div>
      </div>
    </main>
  );
}
