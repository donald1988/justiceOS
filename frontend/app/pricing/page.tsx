"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { SubscriptionPlan } from "@/lib/types";
import { PublicFooter, PublicHeader } from "@/components/public-chrome";

export default function PricingPage() {
  const { t, language } = useI18n();
  function formatPrice(plan: SubscriptionPlan): string {
    if (plan.price_cents === 0) {
      return plan.code === "ENTERPRISE" ? t("pricing.contactSales") : t("pricing.free");
    }
    const price = new Intl.NumberFormat(language, {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: 0,
    }).format(plan.price_cents / 100);
    return t(plan.billing_interval === "MONTH" ? "pricing.perMonth" : "pricing.perYear", { price });
  }
  const plansQuery = useQuery({
    queryKey: ["billing-plans"],
    queryFn: () => apiRequest<SubscriptionPlan[]>("/api/v1/billing/plans/"),
  });

  return (
    <main className="landing-shell">
      <PublicHeader />

      <section className="landing-section">
        <p className="eyebrow">{t("pricing.eyebrow")}</p>
        <h2>{t("pricing.title")}</h2>
        <p className="subtle">{t("pricing.lead")}</p>
        <div className="pricing-grid">
          {plansQuery.data?.map((plan) => (
            <article className="pricing-card" key={plan.code}>
              <h3>{plan.name}</h3>
              <p className="pricing-price">{formatPrice(plan)}</p>
              <p className="subtle">{plan.description}</p>
              <ul className="pricing-features">
                <li>
                  {plan.seat_limit === null
                    ? t("pricing.unlimitedSeats")
                    : t("pricing.seats", { count: plan.seat_limit })}
                </li>
                <li>
                  {plan.matter_limit === null
                    ? t("pricing.unlimitedMatters")
                    : t("pricing.matters", { count: plan.matter_limit })}
                </li>
              </ul>
              <Link className="small-button primary" href="/register">
                {plan.code === "ENTERPRISE" ? t("pricing.contactSales") : t("pricing.getStarted")} <ArrowRight size={14} aria-hidden="true" />
              </Link>
            </article>
          ))}
        </div>
      </section>

      <PublicFooter />
    </main>
  );
}
