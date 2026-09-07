"use client";

import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Plus } from "lucide-react";

import { apiRequest, ApiError } from "@/lib/api-client";
import type { Client } from "@/lib/types";

const clientSchema = z.object({
  display_name: z.string().min(1, "Name is required."),
  primary_email: z.string().email("Enter a valid email address.").optional().or(z.literal("")),
  primary_phone: z.string().optional(),
});

type ClientForm = z.infer<typeof clientSchema>;

export default function ClientsPage() {
  const queryClient = useQueryClient();
  const [formError, setFormError] = useState<string | null>(null);
  const clientsQuery = useQuery({
    queryKey: ["clients"],
    queryFn: () => apiRequest<Client[]>("/api/v1/clients/"),
  });
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ClientForm>({ resolver: zodResolver(clientSchema) });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      await apiRequest("/api/v1/clients/", { method: "POST", body: values });
      reset();
      await queryClient.invalidateQueries({ queryKey: ["clients"] });
    } catch (error) {
      setFormError(error instanceof ApiError ? String(error.detail) : "Could not create client.");
    }
  });

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">Client relationships</p>
          <h1>Clients</h1>
        </div>
      </section>

      <section className="dashboard-grid">
        <section className="panel matters-panel">
          <div className="panel-heading">
            <h2>All clients</h2>
          </div>
          <div className="matter-list">
            {clientsQuery.data?.length === 0 && <p className="empty-state">No clients yet.</p>}
            {clientsQuery.data?.map((client) => (
              <article className="matter-row" key={client.id}>
                <span className="matter-status" aria-hidden="true" />
                <div className="matter-info">
                  <strong>{client.display_name}</strong>
                  <span>{client.primary_email || "No email on file"}</span>
                </div>
              </article>
            ))}
          </div>
        </section>

        <section className="panel calendar-panel">
          <div className="panel-heading">
            <h2>New client</h2>
          </div>
          <form className="simple-form" onSubmit={onSubmit}>
            <label className="field-label" htmlFor="display_name">
              Name
            </label>
            <input className="text-input" id="display_name" {...register("display_name")} />
            {errors.display_name && <p className="field-error">{errors.display_name.message}</p>}

            <label className="field-label" htmlFor="primary_email">
              Email
            </label>
            <input className="text-input" id="primary_email" {...register("primary_email")} />
            {errors.primary_email && <p className="field-error">{errors.primary_email.message}</p>}

            <label className="field-label" htmlFor="primary_phone">
              Phone
            </label>
            <input className="text-input" id="primary_phone" {...register("primary_phone")} />

            {formError && <p className="field-error">{formError}</p>}

            <button className="new-button auth-submit" disabled={isSubmitting} type="submit">
              <Plus size={16} aria-hidden="true" /> Create client
            </button>
          </form>
        </section>
      </section>
    </>
  );
}
