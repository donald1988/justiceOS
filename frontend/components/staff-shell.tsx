"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { BarChart3, BadgeCheck, CreditCard, LogOut, ShieldCheck, UsersRound } from "lucide-react";

import { apiRequest } from "@/lib/api-client";

import { LanguageSwitcher } from "@/components/region-fields";
import { useI18n, type MessageKey } from "@/lib/i18n";
import { signInPathForCurrentPage, useSession } from "@/lib/session";
import type { PlatformRole } from "@/lib/types";

const PAGES: { href: string; label: MessageKey; role: PlatformRole; icon: typeof BadgeCheck }[] = [
  { href: "/staff/insights", label: "staff.nav.insights", role: "platform_auditor", icon: BarChart3 },
  { href: "/staff/subscriptions", label: "staff.nav.subscriptions", role: "platform_auditor", icon: CreditCard },
  { href: "/staff/verification", label: "staff.nav.verification", role: "verification_reviewer", icon: BadgeCheck },
  { href: "/staff/team", label: "staff.nav.team", role: "superuser", icon: UsersRound },
];

/** Frame for the JusticeOS team's pages. Each page needs one platform role; the API checks the
 * same role, so this only decides what to show. Superusers hold every role. */
export default function StaffShell({ role, children }: { role: PlatformRole; children: React.ReactNode }) {
  const { t } = useI18n();
  const pathname = usePathname();
  const router = useRouter();
  const queryClient = useQueryClient();
  const session = useSession();

  async function signOut() {
    await apiRequest("/api/v1/auth/logout/", { method: "POST" });
    await queryClient.invalidateQueries({ queryKey: ["session"] });
    router.push("/login");
  }
  const roles = session.data?.user.platform_roles ?? [];

  let body: React.ReactNode = children;
  if (session.isPending) body = <p className="empty-state">{t("staff.loading")}</p>;
  else if (session.isError)
    body = (
      <p className="empty-state">
        {t("staff.signedOut")}{" "}
        <Link className="vf-link" href={signInPathForCurrentPage()}>
          {t("staff.signIn")}
        </Link>
      </p>
    );
  else if (!roles.includes(role)) body = <p className="empty-state">{t(`staff.denied.${role}` as MessageKey)}</p>;

  return (
    <div className="vs-shell">
      <header className="vs-top">
        <ShieldCheck aria-hidden="true" size={20} />
        <strong>{t("staff.title")}</strong>
        <nav aria-label={t("staff.title")} className="staff-nav">
          {PAGES.filter((page) => roles.includes(page.role)).map((page) => (
            <Link aria-current={pathname.startsWith(page.href) ? "page" : undefined} href={page.href} key={page.href}>
              <page.icon aria-hidden="true" size={15} />
              {t(page.label)}
            </Link>
          ))}
        </nav>
        <span className="staff-tools">
          <LanguageSwitcher />
          {session.data && (
            <button
              aria-label={t("staff.signOut")}
              className="icon-button"
              onClick={signOut}
              title={t("staff.signOut")}
              type="button"
            >
              <LogOut aria-hidden="true" size={16} />
            </button>
          )}
        </span>
      </header>
      <main className="vs-main vf-page">{body}</main>
    </div>
  );
}
