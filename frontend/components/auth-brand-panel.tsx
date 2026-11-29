"use client";

import { CheckCircle2 } from "lucide-react";

import { useI18n, type MessageKey } from "@/lib/i18n";

const HIGHLIGHTS: MessageKey[] = ["brand.highlight1", "brand.highlight2", "brand.highlight3"];

export default function AuthBrandPanel({
  heading,
  copy,
}: {
  heading: string;
  copy: string;
}) {
  const { t } = useI18n();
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
          {HIGHLIGHTS.map((key) => (
            <div className="auth-highlight" key={key}>
              <CheckCircle2 size={16} aria-hidden="true" />
              <span>{t(key)}</span>
            </div>
          ))}
        </div>
      </div>

      <p className="auth-brand-foot">
        &copy; {new Date().getFullYear()} JusticeOS. {t("brand.rights")}
      </p>
    </aside>
  );
}
