import Link from "next/link";
import { ArrowRight, ShieldCheck } from "lucide-react";

export default function LandingPage() {
  return (
    <main className="landing-shell">
      <header className="landing-header">
        <span className="brand">
          <span className="brand-mark">J</span>
          <span>JusticeOS</span>
        </span>
        <nav className="landing-nav">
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
    </main>
  );
}
