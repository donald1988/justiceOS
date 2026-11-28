import Link from "next/link";
import { ArrowRight, CalendarClock, Gavel, ShieldCheck, Sparkles, Users } from "lucide-react";

import FindALawyerWidget from "./find-a-lawyer-widget";

const FEATURES = [
  {
    icon: ShieldCheck,
    title: "Tenant-isolated by design",
    description:
      "Matters, clients, and documents are scoped to your organization at every layer, with ethical walls and adversarial cross-tenant tests baked in.",
  },
  {
    icon: Sparkles,
    title: "AI assistant with real citations",
    description:
      "Ask questions about a matter and get answers grounded in your own authorized documents, always reviewed before they're treated as authoritative.",
  },
  {
    icon: CalendarClock,
    title: "Court prep and deadlines",
    description:
      "Track hearing readiness checklists and deadlines with automatic reminders, so nothing slips through the cracks.",
  },
  {
    icon: Users,
    title: "Client portal included",
    description:
      "Give clients a secure, restricted view of only what you explicitly share with them, without sharing your internal workspace.",
  },
];

export default function LandingPage() {
  return (
    <main className="landing-shell">
      <header className="landing-header">
        <span className="brand">
          <span className="brand-mark">J</span>
          <span>JusticeOS</span>
        </span>
        <nav className="landing-nav">
          <Link href="/directory">Find a lawyer</Link>
          <Link href="/pricing">Pricing</Link>
          <Link href="/login">Sign in</Link>
          <Link className="new-button" href="/register">
            Create account
          </Link>
        </nav>
      </header>
      <section className="landing-hero">
        <p className="eyebrow">
          <ShieldCheck size={14} aria-hidden="true" /> Secure legal operating platform
        </p>
        <h1>The workspace that remembers how you practice law.</h1>
        <p className="subtle">
          Matters, clients, documents, deadlines, and court preparation in one secure, tenant-aware
          workspace built for solo practitioners and law firms.
        </p>
        <div className="landing-actions">
          <Link className="new-button" href="/register">
            Create your workspace <ArrowRight size={16} aria-hidden="true" />
          </Link>
          <Link className="secondary-link" href="/login">
            I already have an account
          </Link>
        </div>
      </section>

      <section className="landing-section">
        <p className="eyebrow">Looking for representation?</p>
        <h2>Find a lawyer or firm near you.</h2>
        <p className="subtle">
          Search by state, category, or specialization — no account needed to browse. Create a
          free account only when you are ready to request a consultation.
        </p>
        <FindALawyerWidget />
      </section>

      <section className="landing-section">
        <p className="eyebrow">
          <Gavel size={14} aria-hidden="true" /> Everything a modern practice needs
        </p>
        <h2>One workspace, from intake to hearing.</h2>
        <p className="subtle">
          JusticeOS replaces scattered spreadsheets, shared drives, and email threads with a single
          tenant-aware system of record for your firm.
        </p>
        <div className="feature-grid">
          {FEATURES.map(({ icon: Icon, title, description }) => (
            <article className="feature-card" key={title}>
              <Icon size={20} aria-hidden="true" />
              <h3>{title}</h3>
              <p>{description}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="landing-section">
        <h2>Simple, transparent pricing.</h2>
        <p className="subtle">
          Start free, upgrade as your firm grows. No hidden fees, no long-term contracts.
        </p>
        <div className="landing-actions">
          <Link className="new-button" href="/pricing">
            See pricing <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </div>
      </section>

      <footer className="landing-footer">
        <span>&copy; {new Date().getFullYear()} JusticeOS. All rights reserved.</span>
        <Link href="/pricing">Pricing</Link>
      </footer>
    </main>
  );
}
