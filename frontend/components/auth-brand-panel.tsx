import { CheckCircle2 } from "lucide-react";

const HIGHLIGHTS = [
  "Tenant-isolated matters, clients, and documents",
  "AI assistant with reviewable, cited answers",
  "Court prep and deadlines tracked automatically",
];

export default function AuthBrandPanel({
  heading,
  copy,
}: {
  heading: string;
  copy: string;
}) {
  return (
    <aside className="auth-brand-panel">
      <span className="brand">
        <span className="brand-mark">J</span>
        <span>JusticeOS</span>
      </span>

      <div className="auth-brand-copy">
        <h2>{heading}</h2>
        <p>{copy}</p>
        <div className="auth-highlights">
          {HIGHLIGHTS.map((highlight) => (
            <div className="auth-highlight" key={highlight}>
              <CheckCircle2 size={16} aria-hidden="true" />
              <span>{highlight}</span>
            </div>
          ))}
        </div>
      </div>

      <p className="auth-brand-foot">&copy; {new Date().getFullYear()} JusticeOS. All rights reserved.</p>
    </aside>
  );
}
