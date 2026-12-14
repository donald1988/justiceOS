"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { LogOut, ShieldCheck } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import { signInPathForCurrentPage, useSession } from "@/lib/session";
import { LanguageSwitcher } from "@/components/region-fields";
import NotificationBell from "@/components/notification-bell";
import VerifyEmailBanner from "@/components/verify-email-banner";
import { useI18n } from "@/lib/i18n";

export default function PortalLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const sessionQuery = useSession();
  const { t } = useI18n();

  useEffect(() => {
    if (sessionQuery.isError) router.replace(signInPathForCurrentPage());
  }, [sessionQuery.isError, router]);

  async function handleSignOut() {
    await apiRequest("/api/v1/auth/logout/", { method: "POST" });
    await queryClient.invalidateQueries({ queryKey: ["session"] });
    router.push("/");
  }

  // Signed out: show only the loader while the redirect runs. Mounting the portal pages
  // here would fire their own requests, re-render the layout and cancel the redirect.
  if (sessionQuery.isLoading || sessionQuery.isError) {
    return <div className="loading-shell">{t("portal.loading")}</div>;
  }

  const user = sessionQuery.data?.user;

  return (
    <main className="portal-shell">
      <header className="portal-header">
        <Link className="brand" href="/portal" aria-label={t("portal.home")}>
          <ShieldCheck size={20} aria-hidden="true" /> {t("portal.brand")}
        </Link>
        <div className="profile-card">
          <NotificationBell />
          <LanguageSwitcher persist />
          <span>
            <strong>{user ? `${user.first_name} ${user.last_name}`.trim() || user.email : ""}</strong>
          </span>
          <button className="icon-button" onClick={handleSignOut} type="button" title={t("portal.signOut")} aria-label={t("portal.signOut")}>
            <LogOut size={16} aria-hidden="true" />
          </button>
        </div>
      </header>
      <div className="content">
        <VerifyEmailBanner />
        {children}
      </div>
    </main>
  );
}
