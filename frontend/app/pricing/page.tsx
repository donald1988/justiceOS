"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import type { SubscriptionPlan } from "@/lib/types";

function formatPrice(plan: SubscriptionPlan): string {
  if (plan.price_cents === 0) return plan.code === "ENTERPRISE" ? "Contact sales" : "Free";
  return `$${(plan.price_cents / 100).toFixed(0)}/${plan.billing_interval === "MONTH" ? "mo" : "yr"}`;
}

export default function PricingPage() {
  const plansQuery = useQuery({
    queryKey: ["billing-plans"],
    queryFn: () => apiRequest<SubscriptionPlan[]>("/api/v1/billing/plans/"),
  });

  return (
    <main className="landing-shell">
      <header className="landing-header">
        <Link className="brand" href="/">
          <span className="brand-mark">J</span>
          <span>JusticeOS</span>
        </Link>
        <nav className="landing-nav">
          <Link href="/directory">Find a lawyer</Link>
          <Link href="/login">Sign in</Link>
          <Link className="new-button" href="/register">
            Create account
          </Link>
        </nav>
      </header>

      <section className="landing-section">
        <p className="eyebrow">Pricing</p>
        <h2>Plans for every size of practice.</h2>
        <p className="subtle">
          Start on the free plan, upgrade whenever your firm needs more seats or matters. Cancel any
          time.
        </p>
        <div className="pricing-grid">
          {plansQuery.data?.map((plan) => (
            <article className="pricing-card" key={plan.code}>
              <h3>{plan.name}</h3>
              <p className="pricing-price">{formatPrice(plan)}</p>
              <p className="subtle">{plan.description}</p>
              <ul className="pricing-features">
                <li>{plan.seat_limit === null ? "Unlimited seats" : `${plan.seat_limit} seats`}</li>
                <li>
                  {plan.matter_limit === null
                    ? "Unlimited active matters"
                    : `${plan.matter_limit} active matters`}
                </li>
              </ul>
              <Link className="small-button primary" href="/register">
                {plan.code === "ENTERPRISE" ? "Contact sales" : "Get started"} <ArrowRight size={14} aria-hidden="true" />
              </Link>
            </article>
          ))}
        </div>
      </section>

      <footer className="landing-footer">
        <span>&copy; {new Date().getFullYear()} JusticeOS. All rights reserved.</span>
        <Link href="/">Home</Link>
      </footer>
    </main>
  );
}
