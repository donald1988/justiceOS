"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, BadgeCheck, CheckSquare, MapPin } from "lucide-react";

import { apiRequest, ApiError } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import { PublicFooter, PublicHeader } from "@/components/public-chrome";
import { useSearchContext } from "@/lib/search-context";
import type { Paginated, PublicProfessional, ServiceGuide } from "@/lib/types";

export default function ServiceDetailPage() {
  const { code } = useParams<{ code: string }>();
  const { t, language, countryName } = useI18n();
  const { context } = useSearchContext();
  const country = context.country;
  const areaCode = code.toUpperCase();
  const countryParam = country ? `country=${country}` : "";

  const serviceQuery = useQuery({
    queryKey: ["service-guide", areaCode, country, language],
    queryFn: () =>
      apiRequest<ServiceGuide>(`/api/v1/professionals/services/${areaCode}/${countryParam ? `?${countryParam}` : ""}`),
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 2,
  });
  const professionalsQuery = useQuery({
    queryKey: ["service-professionals", areaCode, country, language],
    queryFn: () =>
      apiRequest<Paginated<PublicProfessional>>(
        `/api/v1/professionals/directory/?practice_area=${areaCode}&limit=6${countryParam ? `&${countryParam}` : ""}`
      ),
  });
  const service = serviceQuery.data;
  const notFound = serviceQuery.error instanceof ApiError && serviceQuery.error.status === 404;
  const directoryHref = `/directory?specialization=${areaCode}${countryParam ? `&${countryParam}` : ""}`;

  return (
    <main className="landing-shell">
      <PublicHeader />

      <section className="landing-section">
        <Link className="secondary-link" href="/services">
          <ArrowLeft size={14} aria-hidden="true" /> {t("svc.back")}
        </Link>

        {notFound && (
          <>
            <h1 className="page-title">{t("svc.notFoundTitle")}</h1>
            <p className="subtle">{t("svc.notFoundBody")}</p>
          </>
        )}

        {service && (
          <>
            <p className="eyebrow" style={{ marginTop: 18 }}>
              {t("svc.eyebrow")}
            </p>
            <h1 className="page-title">{service.display_name}</h1>
            {country && (
              <p className="subtle small-note">{t("svc.countryNote", { country: countryName(country) })}</p>
            )}
            <p className="service-lead">{service.summary}</p>

            <div className="service-columns">
              <article className="panel service-panel">
                <h2>{t("svc.covers")}</h2>
                <ul className="service-list">
                  {service.typical_matters.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </article>
              <article className="panel service-panel">
                <h2>{t("svc.prepare")}</h2>
                <ul className="service-list checklist">
                  {service.preparation_checklist.map((item) => (
                    <li key={item}>
                      <CheckSquare size={14} aria-hidden="true" /> {item}
                    </li>
                  ))}
                </ul>
              </article>
            </div>

            <p className="service-notice" role="note">
              {t("svc.notice")}
            </p>

            <div className="panel-heading service-pros-heading">
              <h2>{t("svc.offering", { service: service.display_name })}</h2>
              <Link className="secondary-link" href={directoryHref}>
                {t("svc.seeAll")} <ArrowRight size={14} aria-hidden="true" />
              </Link>
            </div>
            {professionalsQuery.data?.results.length === 0 && (
              <p className="empty-state">
                {t("svc.noneListed")} <Link href="/directory">{t("svc.browse")}</Link>.
              </p>
            )}
            <div className="feature-grid">
              {professionalsQuery.data?.results.map((professional) => (
                <article className="feature-card" key={professional.id}>
                  <h3>{professional.professional_name || professional.organization_name}</h3>
                  {professional.professional_name && (
                    <p className="subtle directory-firm">{professional.organization_name}</p>
                  )}
                  {professional.is_verified && (
                    <p className="trust-line verified">
                      <BadgeCheck size={14} aria-hidden="true" /> {t("svc.verified")}
                    </p>
                  )}
                  {(professional.public_location || professional.jurisdiction_name) && (
                    <p className="subtle">
                      <MapPin size={13} aria-hidden="true" />{" "}
                      {[professional.public_location, professional.jurisdiction_name]
                        .filter(Boolean)
                        .join(", ")}
                    </p>
                  )}
                  <Link
                    className="small-button primary"
                    href={`/directory?specialization=${areaCode}${countryParam ? `&${countryParam}` : ""}&q=${encodeURIComponent(
                      professional.professional_name || professional.organization_name
                    )}`}
                  >
                    {t("svc.request")}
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
