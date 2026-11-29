"use client";

import Link from "next/link";
import { ArrowLeft, Eye, EyeOff, Lock, Mail, UserPlus, UserRound } from "lucide-react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { apiRequest, ApiError } from "@/lib/api-client";
import AuthBrandPanel from "@/components/auth-brand-panel";

const registerSchema = z.object({
  first_name: z.string().min(1, "First name is required."),
  last_name: z.string().min(1, "Last name is required."),
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(12, "Password must be at least 12 characters."),
});

type RegisterForm = z.infer<typeof registerSchema>;

export default function RegisterPage() {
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
  } = useForm<RegisterForm>({ resolver: zodResolver(registerSchema) });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      await apiRequest("/api/v1/auth/register/", { method: "POST", body: values });
      await apiRequest("/api/v1/auth/login/", {
        method: "POST",
        body: { email: values.email, password: values.password },
      });
      await queryClient.invalidateQueries({ queryKey: ["session"] });
      router.push("/onboarding");
    } catch (error) {
      setFormError(error instanceof ApiError ? String(error.detail) : "Registration failed.");
    }
  });

  return (
    <main className="auth-split">
      <AuthBrandPanel
        copy="Create your workspace in a minute, then choose your practice details and start working."
        heading="One workspace, from intake to hearing."
      />

      <div className="auth-form-panel">
        <div className="auth-form-inner">
          <Link className="secondary-link auth-back-home" href="/">
            <ArrowLeft size={14} aria-hidden="true" /> Back to home
          </Link>

          <h1>Create your workspace</h1>
          <p className="subtle">Start with your account. You will choose your practice details next.</p>

          <form onSubmit={onSubmit} noValidate>
            <div className="field-row">
              <div>
                <label className="field-label" htmlFor="first_name">
                  First name
                </label>
                <div className="input-group">
                  <UserRound className="input-icon" size={16} aria-hidden="true" />
                  <input className="text-input has-icon" id="first_name" {...register("first_name")} />
                </div>
                {errors.first_name && <p className="field-error">{errors.first_name.message}</p>}
              </div>
              <div>
                <label className="field-label" htmlFor="last_name">
                  Last name
                </label>
                <div className="input-group">
                  <UserRound className="input-icon" size={16} aria-hidden="true" />
                  <input className="text-input has-icon" id="last_name" {...register("last_name")} />
                </div>
                {errors.last_name && <p className="field-error">{errors.last_name.message}</p>}
              </div>
            </div>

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
                autoComplete="new-password"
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
              <UserPlus size={16} aria-hidden="true" /> {isSubmitting ? "Creating account..." : "Create account"}
            </button>
          </form>

          <p className="auth-footer">
            Already have an account? <Link href="/login">Sign in</Link>
          </p>
        </div>
      </div>
    </main>
  );
}
