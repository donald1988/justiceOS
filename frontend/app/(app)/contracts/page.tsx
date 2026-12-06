"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { FilePlus2, LayoutTemplate, Palette } from "lucide-react";

import NoClientsHint from "@/components/no-clients-hint";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import type { ContractSummary, ContractTemplate } from "@/lib/contracts";
import { useI18n, type MessageKey } from "@/lib/i18n";
import type { Client, Matter } from "@/lib/types";

export default function ContractsPage() {
  const { t } = useI18n();
  const router = useRouter();
  const contractsQuery = useQuery({
    queryKey: ["contracts"],
    queryFn: () => apiRequest<ContractSummary[]>("/api/v1/contracts/"),
  });
  const templatesQuery = useQuery({
    queryKey: ["contract-templates"],
    queryFn: () => apiRequest<ContractTemplate[]>("/api/v1/contracts/templates/"),
  });
  const clientsQuery = useQuery({
    queryKey: ["clients"],
    queryFn: () => apiRequest<Client[]>("/api/v1/clients/"),
  });
  const mattersQuery = useQuery({
    queryKey: ["matters"],
    queryFn: () => apiRequest<Matter[]>("/api/v1/matters/"),
  });
  const [templateId, setTemplateId] = useState("");
  const [clientId, setClientId] = useState("");
  const [matterId, setMatterId] = useState("");
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const templates = templatesQuery.data ?? [];
  const firmTemplates = templates.filter((template) => !template.is_starter);
  const starters = templates.filter((template) => template.is_starter);
  const clientMatters = (mattersQuery.data ?? []).filter((matter) => matter.client === clientId);

  async function create(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const contract = await apiRequest<{ id: string }>("/api/v1/contracts/", {
        method: "POST",
        body: { template_id: templateId, client_id: clientId, matter_id: matterId || null, title },
      });
      router.push(`/contracts/${contract.id}`);
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("ct.failed"));
      setBusy(false);
    }
  }

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("ct.eyebrow")}</p>
          <h1>{t("ct.title")}</h1>
          <p className="subtle">{t("ct.lead")}</p>
        </div>
        <span className="row-actions">
          <Link className="small-button" href="/contracts/templates">
            <LayoutTemplate size={14} aria-hidden="true" /> {t("ct.templates")}
          </Link>
          <Link className="small-button" href="/contracts/branding">
            <Palette size={14} aria-hidden="true" /> {t("ct.branding")}
          </Link>
        </span>
      </section>

      <section className="dashboard-grid">
        <section className="panel matters-panel">
          <div className="panel-heading">
            <h2>{t("ct.all")}</h2>
          </div>
          <div className="matter-list">
            {contractsQuery.isSuccess && contractsQuery.data.length === 0 && (
              <p className="empty-state">{t("ct.empty")}</p>
            )}
            {contractsQuery.data?.map((contract) => (
              <Link className="matter-row" href={`/contracts/${contract.id}`} key={contract.id}>
                <span className="matter-status" aria-hidden="true" />
                <div className="matter-info">
                  <strong>{contract.title}</strong>
                  <span>
                    {contract.client_name}
                    {contract.matter_title && <> <b>&middot;</b> {contract.matter_title}</>}
                  </span>
                </div>
                <span className={`status-pill contract-${contract.status.toLowerCase()}`}>
                  {t(`ct.status.${contract.status}` as MessageKey)}
                </span>
              </Link>
            ))}
          </div>
        </section>

        <section className="panel calendar-panel">
          <div className="panel-heading">
            <h2>
              <FilePlus2 size={16} aria-hidden="true" /> {t("ct.new")}
            </h2>
          </div>
          <form className="simple-form" onSubmit={create}>
            <label className="field-label" htmlFor="ct-template">
              {t("ct.template")}
            </label>
            <select className="text-input" id="ct-template" onChange={(e) => setTemplateId(e.target.value)} required value={templateId}>
              <option value="">{t("ct.chooseTemplate")}</option>
              {firmTemplates.length > 0 && (
                <optgroup label={t("ct.yourTemplates")}>
                  {firmTemplates.map((template) => (
                    <option key={template.id} value={template.id}>
                      {template.name}
                    </option>
                  ))}
                </optgroup>
              )}
              <optgroup label={t("ct.starterTemplates")}>
                {starters.map((template) => (
                  <option key={template.id} value={template.id}>
                    {template.name} ({template.language.toUpperCase()})
                  </option>
                ))}
              </optgroup>
            </select>

            <label className="field-label" htmlFor="ct-client">
              {t("ws.client")}
            </label>
            <select
              className="text-input"
              id="ct-client"
              onChange={(e) => {
                setClientId(e.target.value);
                setMatterId("");
              }}
              required
              value={clientId}
            >
              <option value="">{t("matters.selectClient")}</option>
              {clientsQuery.data?.map((client) => (
                <option key={client.id} value={client.id}>
                  {client.display_name}
                </option>
              ))}
            </select>
            <NoClientsHint show={clientsQuery.isSuccess && clientsQuery.data.length === 0} />

            <label className="field-label" htmlFor="ct-matter">
              {t("ct.matter")} <small>({t("common.optional")})</small>
            </label>
            <select className="text-input" disabled={!clientId} id="ct-matter" onChange={(e) => setMatterId(e.target.value)} value={matterId}>
              <option value="">{t("ct.noMatter")}</option>
              {clientMatters.map((matter) => (
                <option key={matter.id} value={matter.id}>
                  {matter.title}
                </option>
              ))}
            </select>

            <label className="field-label" htmlFor="ct-title">
              {t("ct.contractTitle")} <small>({t("common.optional")})</small>
            </label>
            <input className="text-input" id="ct-title" maxLength={255} onChange={(e) => setTitle(e.target.value)} value={title} />

            {error && <p className="field-error">{error}</p>}
            <button className="new-button auth-submit" disabled={busy || !templateId || !clientId} type="submit">
              <FilePlus2 size={16} aria-hidden="true" /> {t("ct.create")}
            </button>
          </form>
        </section>
      </section>
    </>
  );
}
