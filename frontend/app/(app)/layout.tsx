"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  CalendarDays,
  CircleHelp,
  FileSignature,
  FileText,
  FolderKanban,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Receipt,
  Settings,
  ShieldCheck,
  BadgeCheck,
  BarChart3,
  UsersRound,
} from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import { useActivateOrganization } from "@/lib/mutations";
import { signInPathForCurrentPage, staffHome, useMemberships, useSession } from "@/lib/session";
import { useProfileLanguageSync } from "@/lib/reference";
import { LanguageSwitcher } from "@/components/region-fields";
import NotificationBell from "@/components/notification-bell";
import VerifyEmailBanner from "@/components/verify-email-banner";
import { useI18n, type MessageKey } from "@/lib/i18n";

// `anyOf`: the section shows only to members holding one of these permissions (their role's
// "views"). The API enforces the same permissions; hiding just keeps the workspace uncluttered.
const navigation: { label: MessageKey; href: string; icon: typeof LayoutDashboard; anyOf?: string[] }[] = [
  { label: "nav.overview", href: "/dashboard", icon: LayoutDashboard },
  {
    label: "nav.admin",
    href: "/admin",
    icon: ShieldCheck,
    anyOf: ["user.invite", "user.role_assign", "organization.security_manage", "audit.view"],
  },
  { label: "nav.reports", href: "/reports", icon: BarChart3 },
  { label: "nav.tasks", href: "/tasks", icon: ListChecks },
  { label: "nav.schedule", href: "/schedule", icon: CalendarDays },
  { label: "nav.matters", href: "/matters", icon: FolderKanban },
  { label: "nav.clients", href: "/clients", icon: UsersRound, anyOf: ["client.view"] },
  { label: "nav.documents", href: "/documents", icon: FileText },
  { label: "nav.contracts", href: "/contracts", icon: FileSignature, anyOf: ["contract.manage"] },
  { label: "nav.billing", href: "/billing", icon: Receipt, anyOf: ["billing.invoice_view", "billing.invoice_manage"] },
  { label: "nav.verification", href: "/verification", icon: BadgeCheck },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const queryClient = useQueryClient();
  const sessionQuery = useSession();
  const isAuthenticated = sessionQuery.isSuccess;
  const membershipsQuery = useMemberships(isAuthenticated);
  useProfileLanguageSync(sessionQuery.data?.profile);
  const { t } = useI18n();
  const activateOrganization = useActivateOrganization();
  const activatedRef = useRef(false);

  useEffect(() => {
    if (sessionQuery.isError) router.replace(signInPathForCurrentPage());
  }, [sessionQuery.isError, router]);

  async function handleSignOut() {
    await apiRequest("/api/v1/auth/logout/", { method: "POST" });
    await queryClient.invalidateQueries({ queryKey: ["session"] });
    router.push("/");
  }

  useEffect(() => {
    if (!membershipsQuery.isSuccess) return;
    if (membershipsQuery.data.length === 0) {
      // Team members without a firm of their own belong in the platform admin area.
      router.replace(staffHome(sessionQuery.data?.user.platform_roles) ?? "/onboarding");
      return;
    }
    if (sessionQuery.data?.user.must_change_password) {
      router.replace("/account/password");
      return;
    }
    if (membershipsQuery.data[0].mfa_required) {
      // The firm requires two-factor authentication and this member hasn't set it up.
      router.replace("/account/security");
      return;
    }
    if (!activatedRef.current) {
      activatedRef.current = true;
      activateOrganization.mutate(membershipsQuery.data[0].organization.id);
    }
  }, [membershipsQuery.isSuccess, membershipsQuery.data, router, activateOrganization, sessionQuery.data]);

  if (activateOrganization.isError) {
    return (
      <div className="loading-shell">{t("shell.activateFailed")}</div>
    );
  }

  // Child pages (dashboard, matters, clients, documents...) query data scoped to whichever
  // organization is active in the session. Rendering them before activateOrganization settles
  // means their very first fetch races ahead of that session write and comes back empty —
  // nothing re-queries them afterward, so the page looks stuck empty until a manual refresh.
  if (
    sessionQuery.isLoading ||
    membershipsQuery.isLoading ||
    !membershipsQuery.data?.length ||
    !activateOrganization.isSuccess
  ) {
    return <div className="loading-shell">{t("shell.loading")}</div>;
  }

  const organization = membershipsQuery.data[0].organization;
  // Older sessions without permission info see every section (the API still enforces access).
  const memberPermissions = membershipsQuery.data[0].permissions;
  const permissions = { has: (code: string) => !memberPermissions || memberPermissions.includes(code) };
  const user = sessionQuery.data?.user;
  const initials = user ? `${user.first_name?.[0] ?? ""}${user.last_name?.[0] ?? ""}`.toUpperCase() || user.email[0].toUpperCase() : "";

  return (
    <main className="workspace-shell">
      <aside className="sidebar" aria-label={t("shell.primaryNav")}>
        <Link className="brand" href="/dashboard" aria-label={t("shell.home")}>
          <span className="brand-mark">J</span>
          <span>JusticeOS</span>
        </Link>
        <div className="firm-switcher">
          <span className="firm-monogram">{organization.name.slice(0, 2).toUpperCase()}</span>
          <span className="firm-copy">
            <strong>{organization.name}</strong>
            <small>{organization.organization_type === "INDIVIDUAL"
                ? t("shell.individualPractice")
                : t("shell.legalPractice")}</small>
          </span>
        </div>
        <nav className="side-nav">
          {navigation
            .filter(({ anyOf }) => !anyOf || anyOf.some((code) => permissions.has(code)))
            .map(({ label, href, icon: Icon }) => (
            <Link className={pathname?.startsWith(href) ? "nav-item active" : "nav-item"} href={href} key={label}>
              <Icon size={18} aria-hidden="true" />
              {t(label)}
            </Link>
          ))}
        </nav>
        <div className="sidebar-bottom">
          {/* JusticeOS team members also have a firm workspace; this is their way back to the staff pages. */}
          {(user?.platform_roles?.length ?? 0) > 0 && (
            <Link className="nav-item" href={user?.platform_roles?.includes("platform_auditor") ? "/staff/insights" : "/staff/verification"}>
              <ShieldCheck size={18} aria-hidden="true" />
              {t("nav.staff")}
            </Link>
          )}
          <Link className={pathname === "/settings" ? "nav-item active" : "nav-item"} href="/settings">
            <Settings size={18} aria-hidden="true" />
            {t("nav.settings")}
          </Link>
          <a className="support-link" href="mailto:support@justiceos.local">
            <CircleHelp size={16} aria-hidden="true" />
            {t("nav.help")}
          </a>
          <div className="profile-card">
            <span className="avatar avatar-blue">{initials}</span>
            <span>
              <strong>{user ? `${user.first_name} ${user.last_name}`.trim() || user.email : ""}</strong>
              <small>{user?.email}</small>
            </span>
            <button className="icon-button" onClick={handleSignOut} title={t("portal.signOut")} aria-label={t("portal.signOut")} type="button">
              <LogOut size={16} aria-hidden="true" />
            </button>
          </div>
        </div>
      </aside>

      <section className="workspace">
        <header className="topbar">
          <div className="search-box">
            <CalendarDays size={18} aria-hidden="true" />
            <span>{organization.name}</span>
          </div>
          <div className="topbar-actions">
            <NotificationBell />
            <LanguageSwitcher persist />
          </div>
        </header>
        <div className="content">
          <VerifyEmailBanner />
          {children}
        </div>
      </section>
    </main>
  );
}
