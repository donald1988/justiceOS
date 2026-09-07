"use client";

import { useQuery } from "@tanstack/react-query";

import { apiRequest } from "@/lib/api-client";
import { useMemberships } from "@/lib/session";
import type { LegalProfessional } from "@/lib/types";

export default function SettingsPage() {
  const membershipsQuery = useMemberships(true);
  const professionalQuery = useQuery({
    queryKey: ["professional-me"],
    queryFn: () => apiRequest<LegalProfessional>("/api/v1/professionals/me/"),
  });

  const organization = membershipsQuery.data?.[0]?.organization;
  const professional = professionalQuery.data;

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">Workspace</p>
          <h1>Settings</h1>
        </div>
      </section>

      <section className="dashboard-grid">
        <section className="panel matters-panel">
          <div className="panel-heading">
            <h2>Organization</h2>
          </div>
          <div className="settings-body">
            <p>
              <strong>{organization?.name}</strong>
            </p>
            <p className="subtle">{organization?.organization_type}</p>
            <p className="subtle">Timezone: {organization?.timezone}</p>
          </div>
        </section>

        <section className="panel calendar-panel">
          <div className="panel-heading">
            <h2>Professional profile</h2>
          </div>
          <div className="settings-body">
            <p>
              <strong>{professional?.professional_type.display_name}</strong>
            </p>
            <p className="subtle">
              {professional?.practice_areas.map((link) => link.practice_area.display_name).join(", ") ||
                "No practice areas selected."}
            </p>
          </div>
        </section>
      </section>
    </>
  );
}
