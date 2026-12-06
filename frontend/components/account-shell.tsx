"use client";

import Link from "next/link";
import { ArrowLeft } from "lucide-react";

import AuthBrandPanel from "@/components/auth-brand-panel";
import { LanguageSwitcher } from "@/components/region-fields";
import { useI18n } from "@/lib/i18n";

/** Layout shared by the account pages (password, invitation, two-factor setup). */
export default function AccountShell({
  title,
  lead,
  children,
}: {
  title: string;
  lead?: string;
  children: React.ReactNode;
}) {
  const { t } = useI18n();
  return (
    <main className="auth-split">
      <AuthBrandPanel copy={t("login.brandCopy")} heading={t("login.brandHeading")} />
      <div className="auth-form-panel">
        <div className="auth-form-inner">
          <div className="auth-topbar">
            <Link className="secondary-link auth-back-home" href="/">
              <ArrowLeft size={14} aria-hidden="true" /> {t("common.backHome")}
            </Link>
            <LanguageSwitcher />
          </div>
          <h1>{title}</h1>
          {lead && <p className="subtle">{lead}</p>}
          {children}
        </div>
      </div>
    </main>
  );
}

/** Where a signed-in person belongs: a `next` path if safe, else the workspace or the portal. */
export async function landingPath(next: string | null): Promise<string> {
  if (next && next.startsWith("/") && !next.startsWith("//")) return next;
  const { apiRequest } = await import("@/lib/api-client");
  const memberships = await apiRequest<unknown[]>("/api/v1/organizations/memberships/");
  return memberships.length > 0 ? "/dashboard" : "/portal";
}
