"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Plus, Receipt, Send, Trash2, Wallet, X } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { currencyExponent, formatMoney, parseMoney } from "@/lib/money";
import NoClientsHint from "@/components/no-clients-hint";
import { useMemberships } from "@/lib/session";
import type { Client, Invoice, InvoiceStatus, Matter, Paginated, PaymentMethod } from "@/lib/types";

const STATUSES: InvoiceStatus[] = ["DRAFT", "ISSUED", "PARTIALLY_PAID", "PAID", "VOID"];
const METHODS: PaymentMethod[] = ["BANK_TRANSFER", "MOBILE_MONEY", "CARD", "CASH", "CHECK", "OTHER"];
const KINDS = ["FEE", "TIME", "EXPENSE"] as const;

type DraftLine = { kind: (typeof KINDS)[number]; description: string; quantity: string; price: string; tax: string };
const emptyLine = (): DraftLine => ({ kind: "FEE", description: "", quantity: "1", price: "", tax: "0" });

function errorText(error: unknown, fallback: string) {
  return error instanceof ApiError ? formatApiErrorDetail(error.detail) : fallback;
}

function newKey() {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

export default function BillingPage() {
  const { t, tEnum, language } = useI18n();
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const invoicesQuery = useQuery({
    queryKey: ["invoices", statusFilter],
    queryFn: () =>
      apiRequest<Paginated<Invoice>>(
        `/api/v1/billing/invoices/?limit=100${statusFilter ? `&status=${statusFilter}` : ""}`
      ),
  });
  const denied = invoicesQuery.error instanceof ApiError && invoicesQuery.error.status === 403;
  const invoices = invoicesQuery.data?.results ?? [];
  const selected = invoices.find((invoice) => invoice.id === selectedId) ?? null;
  const money = (invoice: Invoice, minor: number) =>
    formatMoney(minor, invoice.currency_code, invoice.currency_exponent, language);

  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["invoices"] });
  }

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("bill.eyebrow")}</p>
          <h1>{t("bill.title")}</h1>
        </div>
        {!denied && (
          <select
            aria-label={t("bill.filterAll")}
            className="text-input billing-filter"
            onChange={(event) => setStatusFilter(event.target.value)}
            value={statusFilter}
          >
            <option value="">{t("bill.filterAll")}</option>
            {STATUSES.map((value) => (
              <option key={value} value={value}>
                {tEnum("invoiceStatus", value)}
              </option>
            ))}
          </select>
        )}
      </section>

      {denied ? (
        <p className="empty-state">{t("bill.denied")}</p>
      ) : (
        <section className="dashboard-grid">
          <section className="panel matters-panel">
            <div className="matter-list">
              {invoicesQuery.isSuccess && invoices.length === 0 && <p className="empty-state">{t("bill.empty")}</p>}
              {invoices.map((invoice) => (
                <button
                  className={`matter-row invoice-row ${invoice.id === selectedId ? "selected" : ""}`}
                  key={invoice.id}
                  onClick={() => setSelectedId(invoice.id)}
                  type="button"
                >
                  <span className={`matter-status invoice-dot status-${invoice.status.toLowerCase()}`} aria-hidden="true" />
                  <span className="matter-info">
                    <strong>
                      {invoice.number ?? t("bill.draftNumber")} · {invoice.client_name}
                    </strong>
                    <span>
                      {tEnum("invoiceStatus", invoice.status)}
                      {invoice.due_date &&
                        ` · ${t("bill.due", { date: new Date(invoice.due_date).toLocaleDateString(language) })}`}
                      {invoice.is_overdue && <b className="overdue-flag"> · {t("bill.overdue")}</b>}
                    </span>
                  </span>
                  <span className="due invoice-amount">
                    {money(invoice, invoice.total_minor)}
                    {invoice.balance_minor > 0 && invoice.status !== "DRAFT" && invoice.status !== "VOID" && (
                      <small>{t("bill.balance", { amount: money(invoice, invoice.balance_minor) })}</small>
                    )}
                  </span>
                </button>
              ))}
            </div>
          </section>

          <section className="panel calendar-panel">
            {selected ? (
              <InvoiceDetail invoice={selected} onChanged={refresh} onClose={() => setSelectedId(null)} />
            ) : (
              <InvoiceComposer onCreated={async (id) => {
                await refresh();
                setSelectedId(id);
              }} />
            )}
          </section>
        </section>
      )}
    </>
  );
}

function InvoiceComposer({ onCreated }: { onCreated: (id: string) => Promise<void> }) {
  const { t, tEnum, language } = useI18n();
  const membershipsQuery = useMemberships(true);
  const orgCurrency = membershipsQuery.data?.[0]?.organization.currency_code ?? "USD";
  const [clientId, setClientId] = useState("");
  const [matterId, setMatterId] = useState("");
  const [currency, setCurrency] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<DraftLine[]>([emptyLine()]);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const clientsQuery = useQuery({ queryKey: ["clients"], queryFn: () => apiRequest<Client[]>("/api/v1/clients/") });
  const mattersQuery = useQuery({ queryKey: ["matters"], queryFn: () => apiRequest<Matter[]>("/api/v1/matters/") });
  const clientMatters = (mattersQuery.data ?? []).filter((matter) => matter.client === clientId);

  const activeCurrency = (currency || orgCurrency).toUpperCase();
  const exponent = currencyExponent(activeCurrency);

  // Cheap enough to recompute every render; the React Compiler memoizes it anyway.
  const totals = (() => {
    let subtotal = 0;
    let tax = 0;
    for (const line of lines) {
      const price = parseMoney(line.price, exponent) ?? 0;
      const quantity = Number(line.quantity.replace(",", ".")) || 0;
      const net = Math.round(quantity * price);
      subtotal += net;
      tax += Math.round((net * (Number(line.tax.replace(",", ".")) || 0)) / 100);
    }
    return { subtotal, tax, total: subtotal + tax };
  })();

  const fmt = (minor: number) => formatMoney(minor, activeCurrency, exponent, language);

  function updateLine(index: number, patch: Partial<DraftLine>) {
    setLines((current) => current.map((line, i) => (i === index ? { ...line, ...patch } : line)));
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    const payloadLines = [];
    for (const line of lines) {
      const price = parseMoney(line.price, exponent);
      const quantity = Number(line.quantity.replace(",", "."));
      const taxPercent = Number(line.tax.replace(",", ".") || "0");
      if (!line.description.trim() || price === null || !(quantity > 0) || !(taxPercent >= 0)) {
        setError(t("bill.createFailed"));
        return;
      }
      payloadLines.push({
        kind: line.kind,
        description: line.description,
        quantity: quantity.toFixed(2),
        unit_price_minor: price,
        tax_rate_bps: Math.round(taxPercent * 100),
      });
    }
    setSaving(true);
    try {
      const invoice = await apiRequest<Invoice>("/api/v1/billing/invoices/", {
        method: "POST",
        body: {
          client_id: clientId,
          matter_id: matterId || null,
          currency_code: activeCurrency,
          due_date: dueDate || null,
          notes,
          lines: payloadLines,
        },
      });
      setLines([emptyLine()]);
      setNotes("");
      await onCreated(invoice.id);
    } catch (submitError) {
      setError(errorText(submitError, t("bill.createFailed")));
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <div className="panel-heading">
        <h2>{t("bill.new")}</h2>
      </div>
      <form className="simple-form" onSubmit={handleSubmit}>
        <label className="field-label" htmlFor="inv-client">{t("bill.client")}</label>
        <select className="text-input" id="inv-client" onChange={(event) => { setClientId(event.target.value); setMatterId(""); }} required value={clientId}>
          <option value="">{t("bill.selectClient")}</option>
          {clientsQuery.data?.map((client) => (
            <option key={client.id} value={client.id}>{client.display_name}</option>
          ))}
        </select>
        <NoClientsHint show={clientsQuery.isSuccess && clientsQuery.data.length === 0} />

        <label className="field-label" htmlFor="inv-matter">{t("bill.matter")}</label>
        <select className="text-input" disabled={!clientId} id="inv-matter" onChange={(event) => setMatterId(event.target.value)} value={matterId}>
          <option value="">{t("bill.noMatter")}</option>
          {clientMatters.map((matter) => (
            <option key={matter.id} value={matter.id}>{matter.title}</option>
          ))}
        </select>

        <div className="field-row">
          <span>
            <label className="field-label" htmlFor="inv-currency">{t("bill.currency")}</label>
            <input className="text-input" id="inv-currency" maxLength={3} onChange={(event) => setCurrency(event.target.value.toUpperCase())} placeholder={orgCurrency} value={currency} />
          </span>
          <span>
            <label className="field-label" htmlFor="inv-due">{t("bill.dueDate")}</label>
            <input className="text-input" id="inv-due" onChange={(event) => setDueDate(event.target.value)} type="date" value={dueDate} />
          </span>
        </div>

        <fieldset className="invoice-lines">
          <legend className="field-label">{t("bill.lines")}</legend>
          {lines.map((line, index) => (
            <div className="invoice-line" key={index}>
              <select aria-label={t("bill.lines")} className="text-input" onChange={(event) => updateLine(index, { kind: event.target.value as DraftLine["kind"] })} value={line.kind}>
                {KINDS.map((kind) => (
                  <option key={kind} value={kind}>{tEnum("lineKind", kind)}</option>
                ))}
              </select>
              <input aria-label={t("bill.lineDescription")} className="text-input line-description" onChange={(event) => updateLine(index, { description: event.target.value })} placeholder={t("bill.lineDescription")} required value={line.description} />
              <input aria-label={t("bill.lineQty")} className="text-input" inputMode="decimal" onChange={(event) => updateLine(index, { quantity: event.target.value })} placeholder={t("bill.lineQty")} value={line.quantity} />
              <input aria-label={t("bill.linePrice")} className="text-input" inputMode="decimal" onChange={(event) => updateLine(index, { price: event.target.value })} placeholder={t("bill.linePrice")} required value={line.price} />
              <input aria-label={t("bill.lineTax")} className="text-input" inputMode="decimal" onChange={(event) => updateLine(index, { tax: event.target.value })} placeholder={t("bill.lineTax")} value={line.tax} />
              <button aria-label={t("bill.removeLine")} className="small-button" disabled={lines.length === 1} onClick={() => setLines((current) => current.filter((_, i) => i !== index))} type="button">
                <Trash2 size={14} aria-hidden="true" />
              </button>
            </div>
          ))}
          <button className="link-button" onClick={() => setLines((current) => [...current, emptyLine()])} type="button">
            <Plus size={12} aria-hidden="true" /> {t("bill.addLine")}
          </button>
        </fieldset>

        <dl className="invoice-totals">
          <dt>{t("bill.subtotal")}</dt><dd>{fmt(totals.subtotal)}</dd>
          <dt>{t("bill.tax")}</dt><dd>{fmt(totals.tax)}</dd>
          <dt>{t("bill.total")}</dt><dd><strong>{fmt(totals.total)}</strong></dd>
        </dl>

        <label className="field-label" htmlFor="inv-notes">{t("bill.notes")}</label>
        <textarea className="text-input" id="inv-notes" maxLength={2000} onChange={(event) => setNotes(event.target.value)} rows={2} value={notes} />

        {error && <p className="field-error">{error}</p>}
        <button className="new-button auth-submit" disabled={saving || !clientId} type="submit">
          <Receipt size={16} aria-hidden="true" /> {saving ? t("bill.saving") : t("bill.saveDraft")}
        </button>
      </form>
    </>
  );
}

function InvoiceDetail({
  invoice,
  onChanged,
  onClose,
}: {
  invoice: Invoice;
  onChanged: () => Promise<void>;
  onClose: () => void;
}) {
  const { t, tEnum, language } = useI18n();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState<PaymentMethod>("BANK_TRANSFER");
  const [reference, setReference] = useState("");
  const money = (minor: number) => formatMoney(minor, invoice.currency_code, invoice.currency_exponent, language);
  const payable = invoice.status === "ISSUED" || invoice.status === "PARTIALLY_PAID";

  async function act(path: string, body?: unknown) {
    setError(null);
    setBusy(true);
    try {
      await apiRequest(`/api/v1/billing/invoices/${invoice.id}/${path}`, { method: "POST", body: body ?? {} });
      await onChanged();
      return true;
    } catch (actionError) {
      setError(errorText(actionError, t("bill.actionFailed")));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function recordPayment(event: React.FormEvent) {
    event.preventDefault();
    const minor = parseMoney(amount, invoice.currency_exponent);
    if (!minor) {
      setError(t("bill.actionFailed"));
      return;
    }
    const ok = await act("payments/", { amount_minor: minor, method, reference, idempotency_key: newKey() });
    if (ok) {
      setAmount("");
      setReference("");
    }
  }

  return (
    <>
      <div className="panel-heading">
        <div>
          <p className="eyebrow">{tEnum("invoiceStatus", invoice.status)}</p>
          <h2>{invoice.number ?? t("bill.draftNumber")} · {invoice.client_name}</h2>
          {invoice.matter_title && <p className="subtle">{invoice.matter_title}</p>}
        </div>
        <button aria-label={t("bill.close")} className="icon-button" onClick={onClose} type="button">
          <X size={16} aria-hidden="true" />
        </button>
      </div>
      <div className="settings-body">
        <table className="invoice-table">
          <tbody>
            {invoice.lines.map((line) => (
              <tr key={line.id}>
                <td>{line.description}<small>{tEnum("lineKind", line.kind)} · {Number(line.quantity)} × {money(line.unit_price_minor)}</small></td>
                <td className="num">{money(line.amount_minor)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <dl className="invoice-totals">
          <dt>{t("bill.subtotal")}</dt><dd>{money(invoice.subtotal_minor)}</dd>
          <dt>{t("bill.tax")}</dt><dd>{money(invoice.tax_minor)}</dd>
          <dt>{t("bill.total")}</dt><dd><strong>{money(invoice.total_minor)}</strong></dd>
          <dt>{t("bill.paid")}</dt><dd>{money(invoice.amount_paid_minor)}</dd>
        </dl>
        {invoice.notes && <p className="subtle">{invoice.notes}</p>}

        {invoice.status === "DRAFT" && (
          <>
            <p className="subtle small-note">{t("bill.issueHint")}</p>
            <button className="small-button primary" disabled={busy} onClick={() => void act("issue/")} type="button">
              <Send size={14} aria-hidden="true" /> {t("bill.issue")}
            </button>
          </>
        )}

        {payable && (
          <form className="payment-form" onSubmit={recordPayment}>
            <strong className="triage-list-title">{t("bill.recordPayment")}</strong>
            <input aria-label={t("bill.amount")} className="text-input" inputMode="decimal" onChange={(event) => setAmount(event.target.value)} placeholder={`${t("bill.amount")} (${money(invoice.balance_minor)})`} required value={amount} />
            <select aria-label={t("bill.method")} className="text-input" onChange={(event) => setMethod(event.target.value as PaymentMethod)} value={method}>
              {METHODS.map((value) => (
                <option key={value} value={value}>{tEnum("payMethod", value)}</option>
              ))}
            </select>
            <input aria-label={t("bill.reference")} className="text-input" onChange={(event) => setReference(event.target.value)} placeholder={t("bill.reference")} value={reference} />
            <button className="small-button primary" disabled={busy} type="submit">
              <Wallet size={14} aria-hidden="true" /> {t("bill.record")}
            </button>
          </form>
        )}

        <strong className="triage-list-title" style={{ marginTop: 14 }}>{t("bill.payments")}</strong>
        {invoice.payments.length === 0 ? (
          <p className="empty-state">{t("bill.noPayments")}</p>
        ) : (
          <ul className="triage-list">
            {invoice.payments.map((payment) => (
              <li key={payment.id}>
                {money(payment.amount_minor)} · {tEnum("payMethod", payment.method)}
                {payment.reference && ` · ${payment.reference}`} ·{" "}
                {new Date(payment.received_at ?? payment.created_at).toLocaleDateString(language)}
              </li>
            ))}
          </ul>
        )}

        {invoice.status !== "VOID" && invoice.amount_paid_minor === 0 && (
          <button
            className="small-button"
            disabled={busy}
            onClick={() => {
              const reason = window.prompt(t("bill.voidPrompt"), "");
              if (reason !== null) void act("void/", { reason });
            }}
            style={{ marginTop: 14 }}
            type="button"
          >
            <Ban size={14} aria-hidden="true" /> {t("bill.void")}
          </button>
        )}
        {error && <p className="field-error">{error}</p>}
      </div>
    </>
  );
}
