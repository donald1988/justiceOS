"use client";

import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { apiRequest, ApiError } from "@/lib/api-client";
import { useSession } from "@/lib/session";
import type { PracticeArea, ProfessionalType } from "@/lib/types";

type AccountType = "INDIVIDUAL" | "LAW_FIRM";

export default function OnboardingPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const sessionQuery = useSession();
  const [step, setStep] = useState(1);
  const [accountType, setAccountType] = useState<AccountType | null>(null);
  const [firmName, setFirmName] = useState("");
  const [professionalTypeId, setProfessionalTypeId] = useState("");
  const [practiceAreaIds, setPracticeAreaIds] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (sessionQuery.isError) router.replace("/login");
  }, [sessionQuery.isError, router]);

  const professionalTypesQuery = useQuery({
    queryKey: ["professional-types"],
    queryFn: () => apiRequest<ProfessionalType[]>("/api/v1/professionals/types/"),
    enabled: step >= 3,
  });
  const practiceAreasQuery = useQuery({
    queryKey: ["practice-areas"],
    queryFn: () => apiRequest<PracticeArea[]>("/api/v1/professionals/practice-areas/"),
    enabled: step >= 4,
  });

  const user = sessionQuery.data?.user;
  const defaultFirmName = user ? `${user.first_name} ${user.last_name} Legal Practice`.trim() : "";

  async function finishOnboarding() {
    setSubmitting(true);
    setError(null);
    try {
      const organizationName = accountType === "INDIVIDUAL" ? defaultFirmName : firmName;
      await apiRequest("/api/v1/organizations/", {
        method: "POST",
        body: { name: organizationName, organization_type: accountType, timezone: "America/New_York" },
      });
      await apiRequest("/api/v1/professionals/me/", {
        method: "POST",
        body: { professional_type_id: professionalTypeId },
      });
      if (practiceAreaIds.length > 0) {
        await apiRequest("/api/v1/professionals/me/practice-areas/", {
          method: "PUT",
          body: { practice_area_ids: practiceAreaIds, primary_id: practiceAreaIds[0] },
        });
      }
      await queryClient.invalidateQueries({ queryKey: ["memberships"] });
      router.push("/dashboard");
    } catch (submitError) {
      setError(submitError instanceof ApiError ? String(submitError.detail) : "Setup failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="auth-shell">
      <div className="auth-card onboarding-card">
        <p className="eyebrow">Step {step} of 4</p>

        {step === 1 && (
          <>
            <h1>How will you use JusticeOS?</h1>
            <div className="onboarding-options">
              <button
                className={accountType === "INDIVIDUAL" ? "onboarding-option selected" : "onboarding-option"}
                onClick={() => setAccountType("INDIVIDUAL")}
                type="button"
              >
                Individual legal professional
              </button>
              <button
                className={accountType === "LAW_FIRM" ? "onboarding-option selected" : "onboarding-option"}
                onClick={() => setAccountType("LAW_FIRM")}
                type="button"
              >
                Law firm / legal organization
              </button>
            </div>
            <button
              className="new-button auth-submit"
              disabled={!accountType}
              onClick={() => setStep(accountType === "LAW_FIRM" ? 2 : 3)}
              type="button"
            >
              Continue
            </button>
          </>
        )}

        {step === 2 && (
          <>
            <h1>Firm information</h1>
            <label className="field-label" htmlFor="firm-name">
              Firm name
            </label>
            <input
              className="text-input"
              id="firm-name"
              onChange={(event) => setFirmName(event.target.value)}
              value={firmName}
            />
            <button className="new-button auth-submit" disabled={!firmName} onClick={() => setStep(3)} type="button">
              Continue
            </button>
          </>
        )}

        {step === 3 && (
          <>
            <h1>What best describes your practice?</h1>
            <div className="onboarding-options">
              {professionalTypesQuery.data?.map((type) => (
                <button
                  className={professionalTypeId === type.id ? "onboarding-option selected" : "onboarding-option"}
                  key={type.id}
                  onClick={() => setProfessionalTypeId(type.id)}
                  type="button"
                >
                  {type.display_name}
                </button>
              ))}
            </div>
            <button
              className="new-button auth-submit"
              disabled={!professionalTypeId}
              onClick={() => setStep(4)}
              type="button"
            >
              Continue
            </button>
          </>
        )}

        {step === 4 && (
          <>
            <h1>Practice areas</h1>
            <p className="subtle">Select any that apply. You can change these later.</p>
            <div className="onboarding-options">
              {practiceAreasQuery.data?.map((area) => (
                <button
                  className={practiceAreaIds.includes(area.id) ? "onboarding-option selected" : "onboarding-option"}
                  key={area.id}
                  onClick={() =>
                    setPracticeAreaIds((current) =>
                      current.includes(area.id)
                        ? current.filter((id) => id !== area.id)
                        : [...current, area.id]
                    )
                  }
                  type="button"
                >
                  {area.display_name}
                </button>
              ))}
            </div>
            {error && <p className="field-error">{error}</p>}
            <button className="new-button auth-submit" disabled={submitting} onClick={finishOnboarding} type="button">
              {submitting ? "Setting up your workspace..." : "Enter JusticeOS"}
            </button>
          </>
        )}
      </div>
    </main>
  );
}
