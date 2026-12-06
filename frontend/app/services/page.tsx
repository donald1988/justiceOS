"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useDeferredValue, useState } from "react";
import { ArrowRight, Search } from "lucide-react";

import { apiRequest } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import LocationPicker from "@/components/location-picker";
import { PublicFooter, PublicHeader } from "@/components/public-chrome";
import { useSearchContext } from "@/lib/search-context";
import type { ServiceGuide } from "@/lib/types";

export default function ServicesPage() {
  const { t, language, countryName } = useI18n();
  const { context } = useSearchContext();
  const country = context.country;
  const [filter, setFilter] = useState("");
  const deferredFilter = useDeferredValue(filter.trim().toLowerCase());
  const servicesQuery = useQuery({
    queryKey: ["service-guides", country, language],
    queryFn: () =>
      apiRequest<ServiceGuide[]>(`/api/v1/professionals/services/${country ? `?country=${country}` : ""}`),
  });
  const services = (servicesQuery.data ?? []).filter(
    (service) =>
      !deferredFilter ||
      [service.display_name, service.summary, ...service.typical_matters]
        .join(" ")
        .toLowerCase()
        .includes(deferredFilter)
  );

  return (
    <main className="landing-shell">
      <PublicHeader />

      <section className="landing-section">
        <p className="eyebrow">{t("svc.eyebrow")}</p>
        <h1 className="page-title">{t("svc.title")}</h1>
        <div className="services-country">
          <LocationPicker countryOnly />
          <p className="subtle small-note">
            {country ? t("svc.countryNote", { country: countryName(country) }) : t("svc.globalNote")}
          </p>
        </div>
        <p className="subtle">{t("svc.lead")}</p>

        <div className="input-group services-search">
          <Search className="input-icon" size={16} aria-hidden="true" />
          <input
            aria-label={t("svc.filterLabel")}
            className="text-input has-icon"
            onChange={(event) => setFilter(event.target.value)}
            placeholder={t("svc.filterPlaceholder")}
            value={filter}
          />
        </div>

        {servicesQuery.isError && (
          <p className="field-error">{t("svc.loadError")}</p>
        )}
        <div className="feature-grid">
          {services.map((service) => (
            <Link className="feature-card service-card" href={`/services/${service.code.toLowerCase()}`} key={service.id}>
              <h2 className="service-card-title">{service.display_name}</h2>
              <p>{service.summary}</p>
              <span className="service-card-footer">
                <span className="subtle">
                  {service.listed_professionals === 0
                    ? t("svc.noPros")
                    : service.listed_professionals === 1
                      ? t("svc.prosOne")
                      : t("svc.prosMany", { count: service.listed_professionals })}
                </span>
                <ArrowRight size={16} aria-hidden="true" />
              </span>
            </Link>
          ))}
          {servicesQuery.isSuccess && services.length === 0 && (
            <p className="empty-state">
              {t("svc.noMatch", { query: filter })}{" "}
              <Link href={country ? `/directory?country=${country}` : "/directory"}>{t("svc.searchDirectory")}</Link>.
            </p>
          )}
        </div>
      </section>

      <PublicFooter />
    </main>
  );
}
