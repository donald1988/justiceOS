"use client";

import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { KeyRound, Plus } from "lucide-react";

import { apiRequest, ApiError } from "@/lib/api-client";
import { flagEmoji, useI18n } from "@/lib/i18n";
import { useCountries, useLanguages } from "@/lib/reference";
import AddClientFromCode from "@/components/add-client-from-code";
import ClientAccounts from "@/components/client-accounts";
import type { Client } from "@/lib/types";

export default function ClientsPage() {
  const queryClient = useQueryClient();
  const { t, countryName, languageName, language } = useI18n();
  const countriesQuery = useCountries();
  const languagesQuery = useLanguages();
  const [formError, setFormError] = useState<string | null>(null);
  const [openAccounts, setOpenAccounts] = useState<string | null>(null);
  const clientsQuery = useQuery({
    queryKey: ["clients"],
    queryFn: () => apiRequest<Client[]>("/api/v1/clients/"),
  });

  const clientSchema = useMemo(
    () =>
      z.object({
        display_name: z.string().min(1, t("validation.name")),
        primary_email: z.string().email(t("validation.email")).optional().or(z.literal("")),
        primary_phone: z.string().optional(),
        country: z.string().optional(),
        preferred_language: z.string().optional(),
      }),
    [t]
  );
  type ClientForm = z.infer<typeof clientSchema>;

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ClientForm>({ resolver: zodResolver(clientSchema) });

  const collator = new Intl.Collator(language);
  const countries = [...(countriesQuery.data ?? [])].sort((a, b) =>
    collator.compare(countryName(a.code), countryName(b.code))
  );

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      // Empty country/language = "same as firm": the API fills in the firm's defaults.
      await apiRequest("/api/v1/clients/", { method: "POST", body: values });
      reset();
      await queryClient.invalidateQueries({ queryKey: ["clients"] });
    } catch (error) {
      setFormError(error instanceof ApiError ? String(error.detail) : t("clients.failed"));
    }
  });

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("clients.eyebrow")}</p>
          <h1>{t("clients.title")}</h1>
        </div>
      </section>

      <section className="dashboard-grid">
        <section className="panel matters-panel">
          <div className="panel-heading">
            <h2>{t("clients.all")}</h2>
          </div>
          <div className="matter-list">
            {clientsQuery.data?.length === 0 && <p className="empty-state">{t("clients.empty")}</p>}
            {clientsQuery.data?.map((client) => (
              <article className="matter-row" key={client.id}>
                <span className="matter-status" aria-hidden="true" />
                <div className="matter-info">
                  <strong>{client.display_name}</strong>
                  <span className="client-meta">
                    {client.primary_email || t("clients.noEmail")}
                    {client.country && (
                      <span title={countryName(client.country)}>
                        <b>·</b> {flagEmoji(client.country)} {countryName(client.country)}
                      </span>
                    )}
                    {client.preferred_language && (
                      <span>
                        <b>·</b> {languageName(client.preferred_language)}
                      </span>
                    )}
                  </span>
                  {openAccounts === client.id && <ClientAccounts clientId={client.id} />}
                </div>
                <button
                  aria-expanded={openAccounts === client.id}
                  className="small-button"
                  onClick={() => setOpenAccounts(openAccounts === client.id ? null : client.id)}
                  type="button"
                >
                  <KeyRound size={13} aria-hidden="true" /> {t("clients.accounts.manage")}
                </button>
              </article>
            ))}
          </div>
        </section>

        <div className="clients-side">
        <AddClientFromCode />
        <section className="panel calendar-panel">
          <div className="panel-heading">
            <h2>{t("clients.new")}</h2>
          </div>
          <form className="simple-form" onSubmit={onSubmit}>
            <label className="field-label" htmlFor="display_name">
              {t("clients.name")}
            </label>
            <input className="text-input" id="display_name" {...register("display_name")} />
            {errors.display_name && <p className="field-error">{errors.display_name.message}</p>}

            <label className="field-label" htmlFor="primary_email">
              {t("common.email")}
            </label>
            <input className="text-input" id="primary_email" {...register("primary_email")} />
            {errors.primary_email && <p className="field-error">{errors.primary_email.message}</p>}

            <label className="field-label" htmlFor="primary_phone">
              {t("clients.phone")}
            </label>
            <input className="text-input" id="primary_phone" {...register("primary_phone")} />

            <label className="field-label" htmlFor="client_country">
              {t("clients.country")}
            </label>
            <select className="text-input" id="client_country" {...register("country")}>
              <option value="">{t("common.sameAsFirm")}</option>
              {countries.map((country) => (
                <option key={country.code} value={country.code}>
                  {flagEmoji(country.code)} {countryName(country.code)}
                </option>
              ))}
            </select>

            <label className="field-label" htmlFor="client_language">
              {t("clients.language")}
            </label>
            <select className="text-input" id="client_language" {...register("preferred_language")}>
              <option value="">{t("common.sameAsFirm")}</option>
              {languagesQuery.data?.map((item) => (
                <option key={item.code} value={item.code}>
                  {languageName(item.code)} — {item.native_name}
                </option>
              ))}
            </select>

            {formError && <p className="field-error">{formError}</p>}

            <button className="new-button auth-submit" disabled={isSubmitting} type="submit">
              <Plus size={16} aria-hidden="true" /> {t("clients.create")}
            </button>
          </form>
        </section>
        </div>
      </section>
    </>
  );
}
