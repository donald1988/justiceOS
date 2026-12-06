"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, BadgeCheck, Building2, ExternalLink, MapPin, Phone, Users } from "lucide-react";

import { apiRequest, ApiError } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { PublicFooter, PublicHeader } from "@/components/public-chrome";
import type { Firm, Office, PublicProfessional } from "@/lib/types";

type FirmDetail = Firm & { team: PublicProfessional[] };

function OfficeCard({ office }: { office: Office }) {
  const { t, countryName } = useI18n();
  return (
    <li className="office-card">
      <strong>
        <MapPin size={14} aria-hidden="true" />{" "}
        {office.name ||
          [office.city?.name, office.city?.path.at(-1)?.name].filter(Boolean).join(", ")}
        {office.is_primary && <span className="inquiry-status">{t("firm.primaryOffice")}</span>}
      </strong>
      {(office.address || office.city) && (
        <span className="subtle">
          {[office.address, office.postal_code, office.city?.name, office.city && countryName(office.city.country)]
            .filter(Boolean)
            .join(", ")}
        </span>
      )}
      {office.phone && (
        <span className="subtle">
          <Phone size={12} aria-hidden="true" /> {office.phone}
        </span>
      )}
      {office.offers_in_person && <span className="subtle">{t("firm.inPerson")}</span>}
    </li>
  );
}

export default function FirmPage() {
  const { id } = useParams<{ id: string }>();
  const { t, languageName, countryName } = useI18n();
  const firmQuery = useQuery({
    queryKey: ["public-firm", id],
    queryFn: () => apiRequest<FirmDetail>(`/api/v1/professionals/firms/${id}/`),
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 2,
  });
  const firm = firmQuery.data;
  const notFound = firmQuery.error instanceof ApiError && firmQuery.error.status === 404;

  return (
    <main className="landing-shell">
      <PublicHeader />
      <section className="landing-section">
        <Link className="secondary-link" href="/directory?kind=firms">
          <ArrowLeft size={14} aria-hidden="true" /> {t("firm.back")}
        </Link>

        {notFound && <p className="empty-state">{t("firm.notFound")}</p>}

        {firm && (
          <>
            <p className="eyebrow" style={{ marginTop: 18 }}>
              {firm.country ? countryName(firm.country) : ""}
            </p>
            <h1 className="page-title">
              <Building2 size={26} aria-hidden="true" /> {firm.name}
            </h1>
            <p className="subtle">
              <Users size={14} aria-hidden="true" />{" "}
              {firm.team_count === 1 ? t("firm.teamOne") : t("firm.team", { count: firm.team_count })}
              {firm.verified_professionals > 0 && (
                <>
                  {" · "}
                  <BadgeCheck size={14} aria-hidden="true" />{" "}
                  {t("firm.verified", { count: firm.verified_professionals })}
                </>
              )}
            </p>

            <div className="service-columns" style={{ marginTop: 20 }}>
              <article className="panel service-panel">
                <h2>{t("firm.about")}</h2>
                {firm.public_description && <p className="service-lead">{firm.public_description}</p>}
                {firm.practice_areas.length > 0 && (
                  <p className="subtle">
                    <strong>{t("firm.practiceAreas")}:</strong> {firm.practice_areas.join(", ")}
                  </p>
                )}
                {firm.languages.length > 0 && (
                  <p className="subtle">
                    <strong>{t("firm.languages")}:</strong> {firm.languages.map(languageName).join(" · ")}
                  </p>
                )}
                {firm.website && (
                  <a className="secondary-link" href={firm.website} rel="noopener noreferrer nofollow" target="_blank">
                    {t("firm.website")} <ExternalLink size={13} aria-hidden="true" />
                  </a>
                )}
              </article>
              <article className="panel service-panel">
                <h2>{t("firm.officesTitle")}</h2>
                <ul className="office-list">
                  {firm.offices.map((office) => (
                    <OfficeCard key={office.id} office={office} />
                  ))}
                </ul>
              </article>
            </div>

            <h2 style={{ marginTop: 32 }}>{t("firm.teamTitle")}</h2>
            <div className="feature-grid">
              {firm.team.map((member) => (
                <article className="feature-card" key={member.id}>
                  <h3>{member.professional_name || member.organization_name}</h3>
                  <p className="subtle">{member.display_title || member.professional_type_name}</p>
                  {member.is_verified ? (
                    <p className="trust-line verified">
                      <BadgeCheck size={14} aria-hidden="true" />
                      {t("dir.verifiedBy")}{" "}
                      {member.verified_credentials.map((c) => `${c.credential_type_label}, ${c.jurisdiction_label}`).join("; ")}
                    </p>
                  ) : (
                    <p className="trust-line">{t("dir.notVerified")}</p>
                  )}
                  {member.practice_areas.length > 0 && <p className="subtle">{member.practice_areas.join(", ")}</p>}
                  <Link
                    className="small-button primary"
                    href={`/directory?${new URLSearchParams({
                      ...(firm.country ? { country: firm.country } : {}),
                      q: member.professional_name || member.organization_name,
                    })}`}
                  >
                    {t("firm.contactLawyer")}
                  </Link>
                </article>
              ))}
            </div>
          </>
        )}
      </section>
      <PublicFooter />
    </main>
  );
}
