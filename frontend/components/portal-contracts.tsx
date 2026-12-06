"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, FileSignature } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import type { ContractSummary } from "@/lib/contracts";
import { useI18n, type MessageKey } from "@/lib/i18n";

/** Contracts firms sent this person to sign; those awaiting a signature come first. */
export default function PortalContracts() {
  const { t } = useI18n();
  const contractsQuery = useQuery({
    queryKey: ["portal-contracts"],
    queryFn: () => apiRequest<ContractSummary[]>("/api/v1/client-portal/contracts/"),
  });
  const contracts = [...(contractsQuery.data ?? [])].sort(
    (a, b) => Number(b.status === "SENT") - Number(a.status === "SENT")
  );
  if (!contractsQuery.isSuccess || contracts.length === 0) return null;

  return (
    <section className="panel matters-panel">
      <div className="panel-heading">
        <h2>
          <FileSignature size={16} aria-hidden="true" /> {t("ct.portal.title")}
        </h2>
      </div>
      <div className="matter-list">
        {contracts.map((contract) => (
          <Link className="matter-row" href={`/portal/contracts/${contract.id}`} key={contract.id}>
            <span className="matter-status" aria-hidden="true" />
            <div className="matter-info">
              <strong>{contract.title}</strong>
              <span>{contract.firm_name}</span>
            </div>
            <span className={`status-pill contract-${contract.status.toLowerCase()}`}>
              {contract.status === "SENT" ? t("ct.portal.toSign") : t(`ct.status.${contract.status}` as MessageKey)}
            </span>
            <ChevronRight className="row-arrow" size={17} aria-hidden="true" />
          </Link>
        ))}
      </div>
    </section>
  );
}
