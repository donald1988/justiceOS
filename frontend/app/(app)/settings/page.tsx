"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { apiRequest, ApiError } from "@/lib/api-client";
import { useCancelSubscription, useSubscribeToPlan } from "@/lib/mutations";
import { useMemberships } from "@/lib/session";
import type { LegalProfessional, OrganizationSubscription, SubscriptionPlan } from "@/lib/types";

export default function SettingsPage() {
  const queryClient = useQueryClient();
  const [billingError, setBillingError] = useState<string | null>(null);
  const membershipsQuery = useMemberships(true);
  const professionalQuery = useQuery({
    queryKey: ["professional-me"],
    queryFn: () => apiRequest<LegalProfessional>("/api/v1/professionals/me/"),
  });
  const plansQuery = useQuery({
    queryKey: ["billing-plans"],
    queryFn: () => apiRequest<SubscriptionPlan[]>("/api/v1/billing/plans/"),
  });
  const subscriptionQuery = useQuery({
    queryKey: ["billing-subscription"],
    queryFn: () => apiRequest<OrganizationSubscription>("/api/v1/billing/subscription/"),
  });
  const subscribeToPlan = useSubscribeToPlan();
  const cancelSubscription = useCancelSubscription();

  const organization = membershipsQuery.data?.[0]?.organization;
  const professional = professionalQuery.data;
  const subscription = subscriptionQuery.data;

  function formatPrice(plan: SubscriptionPlan): string {
    if (plan.price_cents === 0) return plan.code === "ENTERPRISE" ? "Contact sales" : "Free";
    return `$${(plan.price_cents / 100).toFixed(0)}/${plan.billing_interval === "MONTH" ? "mo" : "yr"}`;
  }

  async function handleSubscribe(planCode: string) {
    setBillingError(null);
    try {
      await subscribeToPlan.mutateAsync(planCode);
      await queryClient.invalidateQueries({ queryKey: ["billing-subscription"] });
    } catch (error) {
      setBillingError(error instanceof ApiError ? String(error.detail) : "Could not change plan.");
    }
  }

  async function handleCancel() {
    setBillingError(null);
    try {
      await cancelSubscription.mutateAsync();
      await queryClient.invalidateQueries({ queryKey: ["billing-subscription"] });
    } catch (error) {
      setBillingError(error instanceof ApiError ? String(error.detail) : "Could not cancel plan.");
    }
  }

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">Workspace</p>
          <h1>Settings</h1>
        </div>
      </section>

      <section className="dashboard-grid">
        <section className="panel matters-panel">
          <div className="panel-heading">
            <h2>Organization</h2>
          </div>
          <div className="settings-body">
            <p>
              <strong>{organization?.name}</strong>
            </p>
            <p className="subtle">{organization?.organization_type}</p>
            <p className="subtle">Timezone: {organization?.timezone}</p>
          </div>
        </section>

        <section className="panel calendar-panel">
          <div className="panel-heading">
            <h2>Professional profile</h2>
          </div>
          <div className="settings-body">
            <p>
              <strong>{professional?.professional_type.display_name}</strong>
            </p>
            <p className="subtle">
              {professional?.practice_areas.map((link) => link.practice_area.display_name).join(", ") ||
                "No practice areas selected."}
            </p>
          </div>
        </section>
      </section>

      <section className="panel matters-panel" style={{ marginTop: 24 }}>
        <div className="panel-heading">
          <h2>Billing &amp; plan</h2>
        </div>
        <div className="settings-body">
          {subscription && (
            <p className="subtle">
              Current plan: <strong>{subscription.plan.name}</strong> (
              <span className={`status-pill ${subscription.status === "ACTIVE" ? "approved" : "needs-review"}`}>
                {subscription.status}
              </span>
              ) &middot; Seats used: {subscription.seats_used ?? "-"}
              {subscription.plan.seat_limit !== null ? ` / ${subscription.plan.seat_limit}` : " (unlimited)"}
            </p>
          )}
          {billingError && <p className="field-error">{billingError}</p>}
          <div className="pricing-grid">
            {plansQuery.data?.map((plan) => (
              <article className="pricing-card" key={plan.code}>
                <h3>{plan.name}</h3>
                <p className="pricing-price">{formatPrice(plan)}</p>
                <p className="subtle">{plan.description}</p>
                <ul className="pricing-features">
                  <li>{plan.seat_limit === null ? "Unlimited seats" : `${plan.seat_limit} seats`}</li>
                  <li>{plan.matter_limit === null ? "Unlimited active matters" : `${plan.matter_limit} active matters`}</li>
                </ul>
                {subscription?.plan.code === plan.code ? (
                  <button className="small-button" disabled type="button">
                    Current plan
                  </button>
                ) : (
                  <button
                    className="small-button primary"
                    disabled={subscribeToPlan.isPending}
                    onClick={() => handleSubscribe(plan.code)}
                    type="button"
                  >
                    {plan.code === "ENTERPRISE" ? "Contact sales" : "Choose plan"}
                  </button>
                )}
              </article>
            ))}
          </div>
          {subscription && subscription.plan.code !== "FREE" && subscription.status === "ACTIVE" && (
            <button
              className="small-button"
              disabled={cancelSubscription.isPending}
              onClick={handleCancel}
              style={{ marginTop: 16 }}
              type="button"
            >
              Cancel and downgrade to Free
            </button>
          )}
        </div>
      </section>
    </>
  );
}
