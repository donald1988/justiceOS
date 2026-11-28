"use client";

import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { apiRequest, ApiError } from "@/lib/api-client";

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
    <main className="auth-shell">
      <div className="auth-card-wrap">
        <Link className="secondary-link auth-back-home" href="/">
          <ArrowLeft size={14} aria-hidden="true" /> Back to home
        </Link>
        <form className="auth-card" onSubmit={onSubmit} noValidate>
          <h1>Create your workspace</h1>
          <p className="subtle">Start with your account. You will choose your practice details next.</p>

        <div className="field-row">
          <div>
            <label className="field-label" htmlFor="first_name">
              First name
            </label>
            <input className="text-input" id="first_name" {...register("first_name")} />
            {errors.first_name && <p className="field-error">{errors.first_name.message}</p>}
          </div>
          <div>
            <label className="field-label" htmlFor="last_name">
              Last name
            </label>
            <input className="text-input" id="last_name" {...register("last_name")} />
            {errors.last_name && <p className="field-error">{errors.last_name.message}</p>}
          </div>
        </div>

        <label className="field-label" htmlFor="email">
          Email
        </label>
        <input className="text-input" id="email" type="email" autoComplete="email" {...register("email")} />
        {errors.email && <p className="field-error">{errors.email.message}</p>}

        <label className="field-label" htmlFor="password">
          Password
        </label>
        <input
          className="text-input"
          id="password"
          type="password"
          autoComplete="new-password"
          {...register("password")}
        />
        {errors.password && <p className="field-error">{errors.password.message}</p>}

        {formError && <p className="field-error">{formError}</p>}

        <button className="new-button auth-submit" disabled={isSubmitting || !isHydrated} type="submit">
          {isSubmitting ? "Creating account..." : "Create account"}
        </button>

        <p className="auth-footer">
            Already have an account? <Link href="/login">Sign in</Link>
          </p>
        </form>
      </div>
    </main>
  );
}
