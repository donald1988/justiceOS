"use client";

import Link from "next/link";
import { ArrowRight, CalendarClock, CheckCircle2, Gavel, Search, ShieldCheck, Sparkles, Users } from "lucide-react";

import FindALawyerWidget from "./find-a-lawyer-widget";
import { PublicFooter, PublicHeader } from "@/components/public-chrome";
import { useI18n } from "@/lib/i18n";
import type { MessageKey } from "@/lib/i18n";

const FEATURES: { icon: typeof ShieldCheck; key: string }[] = [
  { icon: ShieldCheck, key: "isolation" },
  { icon: Sparkles, key: "ai" },
  { icon: CalendarClock, key: "court" },
  { icon: Users, key: "portal" },
];

const FIND_POINTS: MessageKey[] = ["home.findPointVerified", "home.findPointFree", "home.findPointBook"];

export default function LandingPage() {
  const { t } = useI18n();
  return (
    <main className="landing-shell">
      <PublicHeader />
      <section className="landing-hero">
        <p className="eyebrow">
          <ShieldCheck size={14} aria-hidden="true" /> {t("home.eyebrow")}
        </p>
        <h1>{t("home.title")}</h1>
        <p className="subtle">{t("home.lead")}</p>
        <div className="landing-actions">
          <Link className="new-button" href="/register">
            {t("home.ctaCreate")} <ArrowRight size={16} aria-hidden="true" />
          </Link>
          <Link className="secondary-link" href="/login">
            {t("home.ctaSignIn")}
          </Link>
        </div>
      </section>

      <section className="landing-section find-section">
        <div className="find-copy">
          <p className="eyebrow">
            <Search size={14} aria-hidden="true" /> {t("home.findEyebrow")}
          </p>
          <h2>{t("home.findTitle")}</h2>
          <p className="subtle">{t("home.findLead")}</p>
          <ul className="find-points">
            {FIND_POINTS.map((key) => (
              <li key={key}>
                <CheckCircle2 size={18} aria-hidden="true" /> {t(key)}
              </li>
            ))}
          </ul>
        </div>
        <FindALawyerWidget />
      </section>

      <section className="landing-section">
        <p className="eyebrow">
          <Gavel size={14} aria-hidden="true" /> {t("home.featuresEyebrow")}
        </p>
        <h2>{t("home.featuresTitle")}</h2>
        <p className="subtle">{t("home.featuresLead")}</p>
        <div className="feature-grid">
          {FEATURES.map(({ icon: Icon, key }) => (
            <article className="feature-card" key={key}>
              <Icon size={20} aria-hidden="true" />
              <h3>{t(`home.feature.${key}.title` as MessageKey)}</h3>
              <p>{t(`home.feature.${key}.body` as MessageKey)}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="landing-section">
        <h2>{t("home.pricingTitle")}</h2>
        <p className="subtle">{t("home.pricingLead")}</p>
        <div className="landing-actions">
          <Link className="new-button" href="/pricing">
            {t("home.pricingCta")} <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </div>
      </section>

      <PublicFooter />
    </main>
  );
}
