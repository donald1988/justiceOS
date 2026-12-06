"use client";

import Link from "next/link";

import { useI18n } from "@/lib/i18n";

/** Shown under a client dropdown when the firm has no client files yet, so an empty list
 * explains itself and points to where clients are added. */
export default function NoClientsHint({ show }: { show: boolean }) {
  const { t } = useI18n();
  if (!show) return null;
  return (
    <p className="subtle small-note">
      {t("clients.noneForSelect")} <Link href="/clients">{t("clients.goToClients")}</Link>
    </p>
  );
}
