"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CreditCard, Lock } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { formatMoney } from "@/lib/money";
import type { Invoice } from "@/lib/types";

const PORTAL_METHODS = ["CARD", "MOBILE_MONEY", "BANK_TRANSFER"] as const;

/** Client-portal view of a client account's issued invoices, with online payment. */
export default function PortalInvoices({ clientId }: { clientId: string }) {
  const { t, tEnum, language } = useI18n();
  const queryClient = useQueryClient();
  const [method, setMethod] = useState<(typeof PORTAL_METHODS)[number]>("CARD");
  const [payingId, setPayingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const queryKey = ["portal-invoices", clientId];

  const invoicesQuery = useQuery({
    queryKey,
    queryFn: () => apiRequest<Invoice[]>(`/api/v1/billing/portal/clients/${clientId}/invoices/`),
  });
  const invoices = invoicesQuery.data ?? [];

  async function pay(invoice: Invoice) {
    setError(null);
    setPayingId(invoice.id);
    try {
      await apiRequest(`/api/v1/billing/portal/clients/${clientId}/invoices/${invoice.id}/pay/`, {
        method: "POST",
        body: {
          amount_minor: invoice.balance_minor,
          method,
          // One key per click: a double-submit or network retry can never charge twice.
          idempotency_key: crypto.randomUUID(),
        },
      });
      await queryClient.invalidateQueries({ queryKey });
    } catch (payError) {
      setError(payError instanceof ApiError ? formatApiErrorDetail(payError.detail) : t("portalBill.payFailed"));
    } finally {
      setPayingId(null);
    }
  }

  return (
    <section className="panel matters-panel" style={{ marginTop: 24 }}>
      <div className="panel-heading">
        <h2>{t("portalBill.title")}</h2>
        {invoices.some((invoice) => invoice.balance_minor > 0) && (
          <label className="inline-check">
            {t("portalBill.method")}
            <select className="text-input" onChange={(event) => setMethod(event.target.value as typeof method)} value={method}>
              {PORTAL_METHODS.map((value) => (
                <option key={value} value={value}>{tEnum("payMethod", value)}</option>
              ))}
            </select>
          </label>
        )}
      </div>
      <div className="matter-list">
        {invoicesQuery.isSuccess && invoices.length === 0 && <p className="empty-state">{t("portalBill.empty")}</p>}
        {invoices.map((invoice) => {
          const money = (minor: number) =>
            formatMoney(minor, invoice.currency_code, invoice.currency_exponent, language);
          return (
            <article className="matter-row invoice-row" key={invoice.id}>
              <span className={`matter-status invoice-dot status-${invoice.status.toLowerCase()}`} aria-hidden="true" />
              <div className="matter-info">
                <strong>{invoice.number} · {invoice.organization_name}</strong>
                <span>
                  {tEnum("invoiceStatus", invoice.status)} · {money(invoice.total_minor)}
                  {invoice.due_date && ` · ${t("bill.due", { date: new Date(invoice.due_date).toLocaleDateString(language) })}`}
                  {invoice.is_overdue && <b className="overdue-flag"> · {t("bill.overdue")}</b>}
                </span>
              </div>
              {invoice.balance_minor > 0 ? (
                <button className="small-button primary" disabled={payingId !== null} onClick={() => void pay(invoice)} type="button">
                  <CreditCard size={14} aria-hidden="true" />{" "}
                  {payingId === invoice.id ? t("portalBill.paying") : t("portalBill.pay", { amount: money(invoice.balance_minor) })}
                </button>
              ) : (
                <span className="status-pill confirmed">{t("portalBill.paid")}</span>
              )}
            </article>
          );
        })}
      </div>
      {error && <p className="field-error" style={{ padding: "0 24px" }}>{error}</p>}
      <p className="subtle small-note" style={{ padding: "0 24px 16px" }}>
        <Lock size={12} aria-hidden="true" /> {t("portalBill.secureNote")}
      </p>
    </section>
  );
}
