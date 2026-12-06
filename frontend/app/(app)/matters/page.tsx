"use client";

import Link from "next/link";

import NoClientsHint from "@/components/no-clients-hint";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Plus } from "lucide-react";

import { apiRequest, ApiError } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { useMemberships } from "@/lib/session";
import type { Client, Matter } from "@/lib/types";

type MatterForm = { title: string; client_id: string; matter_type?: string };

export default function MattersPage() {
  const { t, tEnum } = useI18n();
  const matterSchema = useMemo(
    () =>
      z.object({
        title: z.string().min(1, t("matters.titleRequired")),
        client_id: z.string().min(1, t("matters.clientRequired")),
        matter_type: z.string().optional(),
      }),
    [t]
  );
  const queryClient = useQueryClient();
  const [formError, setFormError] = useState<string | null>(null);
  const membershipsQuery = useMemberships(true);
  const mattersQuery = useQuery({
    queryKey: ["matters"],
    queryFn: () => apiRequest<Matter[]>("/api/v1/matters/"),
  });
  const clientsQuery = useQuery({
    queryKey: ["clients"],
    queryFn: () => apiRequest<Client[]>("/api/v1/clients/"),
  });
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<MatterForm>({ resolver: zodResolver(matterSchema) });

  const myMembershipId = membershipsQuery.data?.[0]?.id;

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      await apiRequest("/api/v1/matters/", {
        method: "POST",
        body: {
          title: values.title,
          client_id: values.client_id,
          matter_type: values.matter_type ?? "",
          lead_lawyer_membership_id: myMembershipId,
        },
      });
      reset();
      await queryClient.invalidateQueries({ queryKey: ["matters"] });
    } catch (error) {
      setFormError(error instanceof ApiError ? String(error.detail) : t("matters.failed"));
    }
  });

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("matters.eyebrow")}</p>
          <h1>{t("matters.title")}</h1>
        </div>
      </section>

      <section className="dashboard-grid">
        <section className="panel matters-panel">
          <div className="panel-heading">
            <h2>{t("matters.all")}</h2>
          </div>
          <div className="matter-list">
            {mattersQuery.data?.length === 0 && <p className="empty-state">{t("matters.empty")}</p>}
            {mattersQuery.data?.map((matter) => (
              <Link className="matter-row" href={`/matters/${matter.id}`} key={matter.id}>
                <span className="matter-status" aria-hidden="true" />
                <div className="matter-info">
                  <strong>{matter.title}</strong>
                  <span>
                    {matter.matter_number} <b>&middot;</b> {tEnum("matterStatus", matter.status)}
                  </span>
                </div>
              </Link>
            ))}
          </div>
        </section>

        <section className="panel calendar-panel">
          <div className="panel-heading">
            <h2>{t("matters.new")}</h2>
          </div>
          <form className="simple-form" onSubmit={onSubmit}>
            <label className="field-label" htmlFor="title">
              {t("ws.title")}
            </label>
            <input className="text-input" id="title" {...register("title")} />
            {errors.title && <p className="field-error">{errors.title.message}</p>}

            <label className="field-label" htmlFor="client_id">
              {t("ws.client")}
            </label>
            <select className="text-input" id="client_id" {...register("client_id")}>
              <option value="">{t("matters.selectClient")}</option>
              {clientsQuery.data?.map((client) => (
                <option key={client.id} value={client.id}>
                  {client.display_name}
                </option>
              ))}
            </select>
            <NoClientsHint show={clientsQuery.isSuccess && clientsQuery.data.length === 0} />
            {errors.client_id && <p className="field-error">{errors.client_id.message}</p>}

            <label className="field-label" htmlFor="matter_type">
              {t("matters.type")}
            </label>
            <input className="text-input" id="matter_type" {...register("matter_type")} />

            {formError && <p className="field-error">{formError}</p>}

            <button className="new-button auth-submit" disabled={isSubmitting} type="submit">
              <Plus size={16} aria-hidden="true" /> {t("matters.create")}
            </button>
          </form>
        </section>
      </section>
    </>
  );
}
