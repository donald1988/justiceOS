"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ImageUp, Save, Trash2 } from "lucide-react";

import ContractDocument from "@/components/contract-document";
import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import type { Branding } from "@/lib/contracts";
import { useI18n } from "@/lib/i18n";

/** Logo, accent colour, letterhead and footer applied to every contract and its PDF. */
export default function BrandingPage() {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const brandingQuery = useQuery({
    queryKey: ["contract-branding"],
    queryFn: () => apiRequest<Branding>("/api/v1/contracts/branding/"),
  });
  const branding = brandingQuery.data;
  const [edits, setEdits] = useState<Partial<Branding>>({});
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!branding) return <p className="empty-state">{t("ct.loading")}</p>;
  const current = { ...branding, ...edits };

  async function run(action: () => Promise<Branding>, message: string) {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      queryClient.setQueryData(["contract-branding"], await action());
      setEdits({});
      setNotice(message);
    } catch (failure) {
      setError(failure instanceof ApiError ? formatApiErrorDetail(failure.detail) : t("ct.failed"));
    } finally {
      setBusy(false);
    }
  }

  const save = () =>
    run(
      () =>
        apiRequest<Branding>("/api/v1/contracts/branding/", {
          method: "PUT",
          body: { accent_color: current.accent_color, letterhead: current.letterhead, footer: current.footer },
        }),
      t("ct.brand.saved")
    );

  const upload = (file: File) => {
    const form = new FormData();
    form.append("logo", file);
    return run(
      () => apiRequest<Branding>("/api/v1/contracts/branding/logo/", { method: "POST", body: form, isFormData: true }),
      t("ct.brand.logoSaved")
    );
  };

  const removeLogo = () =>
    run(() => apiRequest<Branding>("/api/v1/contracts/branding/logo/", { method: "DELETE" }), t("ct.brand.logoRemoved"));

  return (
    <>
      <section className="welcome-row">
        <div>
          <Link className="secondary-link" href="/contracts">
            <ArrowLeft size={14} aria-hidden="true" /> {t("ct.back")}
          </Link>
          <h1>{t("ct.branding")}</h1>
          <p className="subtle">{t("ct.brand.lead")}</p>
        </div>
      </section>

      <section className="contract-workspace">
        <div className="panel contract-editor">
          <span className="field-label">{t("ct.brand.logo")}</span>
          <span className="row-actions">
            <label className="small-button">
              <ImageUp size={14} aria-hidden="true" /> {branding.has_logo ? t("ct.brand.replaceLogo") : t("ct.brand.uploadLogo")}
              <input
                accept="image/png,image/jpeg"
                className="sr-only"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) void upload(file);
                  event.target.value = "";
                }}
                type="file"
              />
            </label>
            {branding.has_logo && (
              <button className="small-button" disabled={busy} onClick={() => void removeLogo()} type="button">
                <Trash2 size={14} aria-hidden="true" /> {t("ct.brand.removeLogo")}
              </button>
            )}
          </span>
          <p className="subtle small-note">{t("ct.brand.logoHint")}</p>

          <label className="field-label" htmlFor="brand-color">
            {t("ct.brand.color")}
          </label>
          <span className="row-actions">
            <input
              className="color-input"
              id="brand-color"
              onChange={(e) => setEdits({ ...edits, accent_color: e.target.value.toUpperCase() })}
              type="color"
              value={current.accent_color}
            />
            <code>{current.accent_color}</code>
          </span>

          <label className="field-label" htmlFor="brand-letterhead">
            {t("ct.brand.letterhead")}
          </label>
          <textarea
            className="text-input"
            id="brand-letterhead"
            maxLength={500}
            onChange={(e) => setEdits({ ...edits, letterhead: e.target.value })}
            placeholder={t("ct.brand.letterheadHint")}
            rows={4}
            value={current.letterhead}
          />

          <label className="field-label" htmlFor="brand-footer">
            {t("ct.brand.footer")}
          </label>
          <input
            className="text-input"
            id="brand-footer"
            maxLength={255}
            onChange={(e) => setEdits({ ...edits, footer: e.target.value })}
            value={current.footer}
          />

          <button className="new-button" disabled={busy || Object.keys(edits).length === 0} onClick={() => void save()} type="button">
            <Save size={15} aria-hidden="true" /> {t("ct.brand.save")}
          </button>
          {notice && <p className="service-notice" role="status">{notice}</p>}
          {error && <p className="field-error">{error}</p>}
        </div>

        <div className="contract-preview">
          <ContractDocument
            branding={{ ...current, has_logo: branding.has_logo }}
            firmName={branding.firm_name}
            logoUrl={`/api/v1/contracts/branding/logo/?v=${encodeURIComponent(branding.updated_at)}`}
            preview={{
              title: t("ct.brand.sampleTitle"),
              language: "en",
              missing: [],
              sections: [
                { id: "a", heading: t("ct.brand.sampleHeading"), body: t("ct.brand.sampleBody") },
              ],
            }}
          />
        </div>
      </section>
    </>
  );
}
