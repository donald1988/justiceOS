"use client";

import Link from "next/link";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Plus } from "lucide-react";

import { apiRequest, ApiError } from "@/lib/api-client";
import { useMemberships } from "@/lib/session";
import type { Client, Matter } from "@/lib/types";

const matterSchema = z.object({
  title: z.string().min(1, "Title is required."),
  client_id: z.string().min(1, "Select a client."),
  matter_type: z.string().optional(),
});

type MatterForm = z.infer<typeof matterSchema>;

export default function MattersPage() {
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
      setFormError(error instanceof ApiError ? String(error.detail) : "Could not create matter.");
    }
  });

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">Matter work</p>
          <h1>Matters</h1>
        </div>
      </section>

      <section className="dashboard-grid">
        <section className="panel matters-panel">
          <div className="panel-heading">
            <h2>All matters</h2>
          </div>
          <div className="matter-list">
            {mattersQuery.data?.length === 0 && <p className="empty-state">No matters yet.</p>}
            {mattersQuery.data?.map((matter) => (
              <Link className="matter-row" href={`/matters/${matter.id}`} key={matter.id}>
                <span className="matter-status" aria-hidden="true" />
                <div className="matter-info">
                  <strong>{matter.title}</strong>
                  <span>
                    {matter.matter_number} <b>&middot;</b> {matter.status}
                  </span>
                </div>
              </Link>
            ))}
          </div>
        </section>

        <section className="panel calendar-panel">
          <div className="panel-heading">
            <h2>New matter</h2>
          </div>
          <form className="simple-form" onSubmit={onSubmit}>
            <label className="field-label" htmlFor="title">
              Title
            </label>
            <input className="text-input" id="title" {...register("title")} />
            {errors.title && <p className="field-error">{errors.title.message}</p>}

            <label className="field-label" htmlFor="client_id">
              Client
            </label>
            <select className="text-input" id="client_id" {...register("client_id")}>
              <option value="">Select a client</option>
              {clientsQuery.data?.map((client) => (
                <option key={client.id} value={client.id}>
                  {client.display_name}
                </option>
              ))}
            </select>
            {errors.client_id && <p className="field-error">{errors.client_id.message}</p>}

            <label className="field-label" htmlFor="matter_type">
              Matter type
            </label>
            <input className="text-input" id="matter_type" {...register("matter_type")} />

            {formError && <p className="field-error">{formError}</p>}

            <button className="new-button auth-submit" disabled={isSubmitting} type="submit">
              <Plus size={16} aria-hidden="true" /> Create matter
            </button>
          </form>
        </section>
      </section>
    </>
  );
}
