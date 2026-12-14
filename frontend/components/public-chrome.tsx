"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { Menu, X } from "lucide-react";

import { LanguageSwitcher } from "@/components/region-fields";
import { useI18n } from "@/lib/i18n";
import type { MessageKey } from "@/lib/i18n";

const NAV: { href: string; label: MessageKey }[] = [
  { href: "/directory", label: "pub.nav.findLawyer" },
  { href: "/match", label: "match.nav" },
  { href: "/services", label: "pub.nav.services" },
  { href: "/pricing", label: "pub.nav.professionals" },
];

/** Shared header for every public (signed-out) page, so navigation stays consistent. */
export function PublicHeader() {
  const pathname = usePathname();
  const { t } = useI18n();
  const [open, setOpen] = useState(false);

  return (
    <header className="landing-header">
      <Link className="brand" href="/">
        <span className="brand-mark">J</span>
        <span>JusticeOS</span>
      </Link>
      {/* On phones the nav collapses behind the menu button, so sign-in stays in the bar itself. */}
      <Link className="new-button public-signin-mobile" href="/login">
        {t("pub.nav.signIn")}
      </Link>
      <button
        aria-controls="public-nav"
        aria-expanded={open}
        aria-label={open ? t("pub.menu.close") : t("pub.menu.open")}
        className="public-menu-toggle"
        onClick={() => setOpen((value) => !value)}
        type="button"
      >
        {open ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />}
      </button>
      <nav
        aria-label={t("pub.nav.label")}
        className={open ? "landing-nav open" : "landing-nav"}
        id="public-nav"
      >
        {NAV.map((item) => (
          <Link
            aria-current={pathname.startsWith(item.href) ? "page" : undefined}
            href={item.href}
            key={item.href}
            onClick={() => setOpen(false)}
          >
            {t(item.label)}
          </Link>
        ))}
        <LanguageSwitcher />
        {/* One entry point: the sign-in page links to account creation for new users. */}
        <Link className="new-button public-signin-desktop" href="/login">
          {t("pub.nav.signIn")}
        </Link>
      </nav>
    </header>
  );
}

export function PublicFooter() {
  const { t } = useI18n();
  return (
    <footer className="landing-footer public-footer">
      <span>{t("pub.footer.rights", { year: new Date().getFullYear() })}</span>
      <nav aria-label={t("pub.footer.label")}>
        <Link href="/directory">{t("pub.nav.findLawyer")}</Link>
        <Link href="/services">{t("pub.nav.services")}</Link>
        <Link href="/pricing">{t("pub.footer.pricing")}</Link>
      </nav>
      <p className="public-disclaimer">{t("pub.footer.disclaimer")}</p>
    </footer>
  );
}
