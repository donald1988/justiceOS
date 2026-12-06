"use client";

import Link from "next/link";

import NoClientsHint from "@/components/no-clients-hint";
import { useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Plus } from "lucide-react";

import { apiRequest, ApiError } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { usePracticeAreas } from "@/lib/reference";
import { useMemberships } from "@/lib/session";
import type { Client, Matter } from "@/lib/types";

// "shared:<id>" = the platform's practice areas; "firm:<id>" = areas this firm added itself.
type MatterForm = { title: string; client_id: string; area?: string };
type FirmArea = { id: string; name: string };
const ADD_AREA = "__add__";

export default function MattersPage() {
  const { t, tEnum } = useI18n();
  const matterSchema = useMemo(
    () =>
      z.object({
        title: z.string().min(1, t("matters.titleRequired")),
        client_id: z.string().min(1, t("matters.clientRequired")),
        area: z.string().optional(),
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
    setValue,
    control,
    formState: { errors, isSubmitting },
  } = useForm<MatterForm>({ resolver: zodResolver(matterSchema) });

  const myMembershipId = membershipsQuery.data?.[0]?.id;
  // The firm's country decides which areas apply (e.g. OHADA business law in Cameroon).
  const areasQuery = usePracticeAreas(membershipsQuery.data?.[0]?.organization.country ?? "");
  const firmAreasQuery = useQuery({
    queryKey: ["firm-practice-areas"],
    queryFn: () => apiRequest<FirmArea[]>("/api/v1/matters/practice-areas/"),
  });
  const areaName = (matter: Matter) =>
    areasQuery.data?.find((area) => area.id === matter.practice_area)?.display_name ||
    firmAreasQuery.data?.find((area) => area.id === matter.firm_practice_area)?.name ||
    matter.matter_type;
  // Controlled select: a newly added firm area must exist as an option before it is selected.
  const area = useWatch({ control, name: "area" }) ?? "";
  const adding = area === ADD_AREA;
  const [newArea, setNewArea] = useState("");
  const [areaError, setAreaError] = useState<string | null>(null);

  async function addArea() {
    setAreaError(null);
    try {
      const area = await apiRequest<FirmArea>("/api/v1/matters/practice-areas/", {
        method: "POST",
        body: { name: newArea },
      });
      await queryClient.invalidateQueries({ queryKey: ["firm-practice-areas"] });
      setValue("area", `firm:${area.id}`);
      setNewArea("");
    } catch (error) {
      setAreaError(error instanceof ApiError ? String(error.detail) : t("matters.addAreaFailed"));
    }
  }

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      await apiRequest("/api/v1/matters/", {
        method: "POST",
        body: {
          title: values.title,
          client_id: values.client_id,
          practice_area_id: values.area?.startsWith("shared:") ? values.area.slice(7) : null,
          firm_practice_area_id: values.area?.startsWith("firm:") ? values.area.slice(5) : null,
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
                    {areaName(matter) && (
                      <>
                        {" "}
                        <b>&middot;</b> {areaName(matter)}
                      </>
                    )}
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
            <select
              className="text-input"
              id="matter_type"
              onChange={(event) => setValue("area", event.target.value)}
              value={area}
            >
              <option value="">{t("matters.typeNone")}</option>
              {areasQuery.data?.map((area) => (
                <option key={area.id} value={`shared:${area.id}`}>
                  {area.display_name}
                </option>
              ))}
              {(firmAreasQuery.data?.length ?? 0) > 0 && (
                <optgroup label={t("matters.firmAreas")}>
                  {firmAreasQuery.data?.map((area) => (
                    <option key={area.id} value={`firm:${area.id}`}>
                      {area.name}
                    </option>
                  ))}
                </optgroup>
              )}
              <option value={ADD_AREA}>{t("matters.addArea")}</option>
            </select>
            {adding && (
              <div className="row-actions">
                <input
                  aria-label={t("matters.newAreaName")}
                  autoFocus
                  className="text-input"
                  maxLength={64}
                  onChange={(event) => setNewArea(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") {
                      event.preventDefault();
                      void addArea();
                    }
                  }}
                  placeholder={t("matters.newAreaName")}
                  value={newArea}
                />
                <button
                  className="small-button primary"
                  disabled={newArea.trim().length < 2}
                  onClick={() => void addArea()}
                  type="button"
                >
                  {t("matters.saveArea")}
                </button>
              </div>
            )}
            {adding && <p className="subtle small-note">{t("matters.addAreaHint")}</p>}
            {areaError && <p className="field-error">{areaError}</p>}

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
