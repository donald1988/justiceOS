"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { UserPlus } from "lucide-react";

import { apiRequest, ApiError } from "@/lib/api-client";
import { useCancelSubscription, useCreateTeamMember, useSubscribeToPlan } from "@/lib/mutations";
import { useMemberships } from "@/lib/session";
import { useI18n } from "@/lib/i18n";
import CredentialsManager from "@/components/credentials-manager";
import FirmAdmin from "@/components/firm-admin";
import ServiceAreasManager from "@/components/service-areas-manager";
import InquiryReview from "@/components/inquiry-review";
import ListingEditor from "@/components/listing-editor";
import type {
  DirectoryInquiry,
  Jurisdiction,
  LegalProfessional,
  OrganizationRole,
  OrganizationSubscription,
  SubscriptionPlan,
  TeamMember,
} from "@/lib/types";

export default function SettingsPage() {
  const queryClient = useQueryClient();
  const { t, tEnum, language } = useI18n();
  const [billingError, setBillingError] = useState<string | null>(null);
  const [teamError, setTeamError] = useState<string | null>(null);
  const [showDecided, setShowDecided] = useState(false);
  const [newMemberFirstName, setNewMemberFirstName] = useState("");
  const [newMemberLastName, setNewMemberLastName] = useState("");
  const [newMemberEmail, setNewMemberEmail] = useState("");
  const [newMemberRoleId, setNewMemberRoleId] = useState("");
  const membershipsQuery = useMemberships(true);
  const professionalQuery = useQuery({
    queryKey: ["professional-me"],
    queryFn: () => apiRequest<LegalProfessional>("/api/v1/professionals/me/"),
  });

  const orgCountry = membershipsQuery.data?.[0]?.organization.country ?? "";
  const jurisdictionsQuery = useQuery({
    queryKey: ["jurisdictions", orgCountry],
    queryFn: () => apiRequest<Jurisdiction[]>(`/api/v1/jurisdictions/?country=${orgCountry}`),
    enabled: Boolean(orgCountry),
  });
  // Sub-national jurisdictions where licensing is sub-national (US states, CA provinces),
  // otherwise the national one (CM, FR...). Federal/supranational aren't a place of practice.
  const countryJurisdictions = jurisdictionsQuery.data ?? [];
  const subNational = countryJurisdictions.filter((j) => j.level === "STATE");
  const practiceJurisdictions = subNational.length
    ? subNational
    : countryJurisdictions.filter((j) => j.level === "NATIONAL");

  const inquiriesQuery = useQuery({
    queryKey: ["directory-inquiries"],
    queryFn: () => apiRequest<DirectoryInquiry[]>("/api/v1/professionals/directory/inquiries/"),
    enabled: Boolean(professionalQuery.data),
  });

  const allInquiries = inquiriesQuery.data ?? [];
  const openInquiries = allInquiries.filter((inquiry) => inquiry.status === "NEW");
  const visibleInquiries = showDecided ? allInquiries : openInquiries;

  const plansQuery = useQuery({
    queryKey: ["billing-plans"],
    queryFn: () => apiRequest<SubscriptionPlan[]>("/api/v1/billing/plans/"),
  });
  const subscriptionQuery = useQuery({
    queryKey: ["billing-subscription"],
    queryFn: () => apiRequest<OrganizationSubscription>("/api/v1/billing/subscription/"),
  });
  const subscribeToPlan = useSubscribeToPlan();
  const cancelSubscription = useCancelSubscription();

  const organization = membershipsQuery.data?.[0]?.organization;
  const isFirm = organization?.organization_type !== "INDIVIDUAL";
  const teamQuery = useQuery({
    queryKey: ["team"],
    queryFn: () => apiRequest<TeamMember[]>("/api/v1/organizations/team/"),
    enabled: isFirm,
  });
  const rolesQuery = useQuery({
    queryKey: ["organization-roles"],
    queryFn: () => apiRequest<OrganizationRole[]>("/api/v1/organizations/roles/"),
    enabled: isFirm,
  });
  const createTeamMember = useCreateTeamMember();

  async function handleAddTeamMember() {
    setTeamError(null);
    try {
      await createTeamMember.mutateAsync({
        first_name: newMemberFirstName,
        last_name: newMemberLastName,
        email: newMemberEmail,
        role_id: newMemberRoleId,
      });
      setNewMemberFirstName("");
      setNewMemberLastName("");
      setNewMemberEmail("");
      setNewMemberRoleId("");
      await queryClient.invalidateQueries({ queryKey: ["team"] });
    } catch (error) {
      setTeamError(error instanceof ApiError ? String(error.detail) : t("set.addFailed"));
    }
  }
  const professional = professionalQuery.data;
  const subscription = subscriptionQuery.data;

  function formatPrice(plan: SubscriptionPlan): string {
    if (plan.price_cents === 0) {
      return plan.code === "ENTERPRISE" ? t("pricing.contactSales") : t("pricing.free");
    }
    const price = new Intl.NumberFormat(language, {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: 0,
    }).format(plan.price_cents / 100);
    return t(plan.billing_interval === "MONTH" ? "pricing.perMonth" : "pricing.perYear", { price });
  }

  async function handleSubscribe(planCode: string) {
    setBillingError(null);
    try {
      await subscribeToPlan.mutateAsync(planCode);
      await queryClient.invalidateQueries({ queryKey: ["billing-subscription"] });
    } catch (error) {
      setBillingError(error instanceof ApiError ? String(error.detail) : t("set.changeFailed"));
    }
  }

  async function handleCancel() {
    setBillingError(null);
    try {
      await cancelSubscription.mutateAsync();
      await queryClient.invalidateQueries({ queryKey: ["billing-subscription"] });
    } catch (error) {
      setBillingError(error instanceof ApiError ? String(error.detail) : t("set.cancelFailed"));
    }
  }

  return (
    <>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{t("set.eyebrow")}</p>
          <h1>{t("set.title")}</h1>
        </div>
      </section>

      <section className="dashboard-grid">
        <section className="panel matters-panel">
          <div className="panel-heading">
            <h2>{t("set.organization")}</h2>
          </div>
          <div className="settings-body">
            <p>
              <strong>{organization?.name}</strong>
            </p>
            <p className="subtle">{tEnum("orgType", organization?.organization_type)}</p>
            <p className="subtle">{t("set.timezone", { timezone: organization?.timezone ?? "" })}</p>
          </div>
        </section>

        <section className="panel calendar-panel">
          <div className="panel-heading">
            <h2>{t("set.profile")}</h2>
          </div>
          <div className="settings-body">
            <p>
              <strong>{professional?.professional_type.display_name}</strong>
            </p>
            <p className="subtle">
              {professional?.practice_areas.map((link) => link.practice_area.display_name).join(", ") ||
                t("set.noAreas")}
            </p>

            {professional && (
              <ListingEditor
                key={professionalQuery.dataUpdatedAt}
                professional={professional}
                country={orgCountry}
                jurisdictions={practiceJurisdictions}
              />
            )}
          </div>
        </section>
      </section>

      {professional && <CredentialsManager />}
      {professional && <ServiceAreasManager defaultCountry={orgCountry} />}
      {isFirm && orgCountry && <FirmAdmin country={orgCountry} />}

      {allInquiries.length > 0 && (
        <section className="panel matters-panel" style={{ marginTop: 24 }}>
          <div className="panel-heading">
            <h2>
              {t("set.inquiries")}{" "}
              <span className="inquiry-status">{t("set.open", { count: openInquiries.length })}</span>
            </h2>
            <label className="inline-check">
              <input
                checked={showDecided}
                onChange={(event) => setShowDecided(event.target.checked)}
                type="checkbox"
              />
              {t("set.showDecided")}
            </label>
          </div>
          {visibleInquiries.length === 0 && (
            <p className="empty-state" style={{ padding: "0 24px 16px" }}>
              {t("set.noOpen")}
            </p>
          )}
          <div className="inquiry-list">
            {visibleInquiries.map((inquiry) => (
              <InquiryReview inquiry={inquiry} key={inquiry.id} />
            ))}
          </div>
        </section>
      )}

      {isFirm && (
        <section className="panel matters-panel" style={{ marginTop: 24 }}>
          <div className="panel-heading">
            <h2>{t("set.team")}</h2>
          </div>
          <div className="settings-body">
            <p className="subtle">{t("set.teamLead", { firm: organization?.name ?? "" })}</p>

            <div className="matter-list" style={{ marginTop: 12 }}>
              {teamQuery.data?.map((member) => (
                <div className="matter-row" key={member.id} style={{ gridTemplateColumns: "minmax(0,1fr) auto" }}>
                  <div className="matter-info">
                    <strong>
                      {member.first_name} {member.last_name}
                    </strong>
                    <span>{member.email}</span>
                  </div>
                  <span className="status-pill confirmed">{member.role_name}</span>
                </div>
              ))}
            </div>

            <div className="inline-form" style={{ marginTop: 16 }}>
              <input
                className="text-input"
                onChange={(event) => setNewMemberFirstName(event.target.value)}
                placeholder={t("common.firstName")}
                value={newMemberFirstName}
              />
              <input
                className="text-input"
                onChange={(event) => setNewMemberLastName(event.target.value)}
                placeholder={t("common.lastName")}
                value={newMemberLastName}
              />
              <input
                className="text-input"
                onChange={(event) => setNewMemberEmail(event.target.value)}
                placeholder={t("common.email")}
                type="email"
                value={newMemberEmail}
              />
              <select
                className="text-input"
                onChange={(event) => setNewMemberRoleId(event.target.value)}
                value={newMemberRoleId}
              >
                <option value="">{t("set.selectRole")}</option>
                {rolesQuery.data?.map((role) => (
                  <option key={role.id} value={role.id}>
                    {role.name}
                  </option>
                ))}
              </select>
              <button
                className="small-button primary"
                disabled={
                  createTeamMember.isPending ||
                  !newMemberFirstName ||
                  !newMemberLastName ||
                  !newMemberEmail ||
                  !newMemberRoleId
                }
                onClick={handleAddTeamMember}
                type="button"
              >
                <UserPlus size={14} aria-hidden="true" />{" "}
                {createTeamMember.isPending ? t("set.adding") : t("set.addLawyer")}
              </button>
            </div>
            {teamError && <p className="field-error">{teamError}</p>}
          </div>
        </section>
      )}

      <section className="panel matters-panel" style={{ marginTop: 24 }}>
        <div className="panel-heading">
          <h2>{t("set.billing")}</h2>
        </div>
        <div className="settings-body">
          {subscription && (
            <p className="subtle">
              {t("set.currentPlan")} <strong>{subscription.plan.name}</strong> (
              <span className={`status-pill ${subscription.status === "ACTIVE" ? "approved" : "needs-review"}`}>
                {tEnum("subStatus", subscription.status)}
              </span>
              ) &middot; {t("set.seatsUsed", { used: subscription.seats_used ?? "-" })}
              {subscription.plan.seat_limit !== null
                ? ` / ${subscription.plan.seat_limit}`
                : ` ${t("set.unlimited")}`}
            </p>
          )}
          {billingError && <p className="field-error">{billingError}</p>}
          <div className="pricing-grid">
            {plansQuery.data?.map((plan) => (
              <article className="pricing-card" key={plan.code}>
                <h3>{plan.name}</h3>
                <p className="pricing-price">{formatPrice(plan)}</p>
                <p className="subtle">{plan.description}</p>
                <ul className="pricing-features">
                  <li>
                    {plan.seat_limit === null
                      ? t("pricing.unlimitedSeats")
                      : t("pricing.seats", { count: plan.seat_limit })}
                  </li>
                  <li>
                    {plan.matter_limit === null
                      ? t("pricing.unlimitedMatters")
                      : t("pricing.matters", { count: plan.matter_limit })}
                  </li>
                </ul>
                {subscription?.plan.code === plan.code ? (
                  <button className="small-button" disabled type="button">
                    {t("set.currentPlanButton")}
                  </button>
                ) : (
                  <button
                    className="small-button primary"
                    disabled={subscribeToPlan.isPending}
                    onClick={() => handleSubscribe(plan.code)}
                    type="button"
                  >
                    {plan.code === "ENTERPRISE" ? t("pricing.contactSales") : t("set.choosePlan")}
                  </button>
                )}
              </article>
            ))}
          </div>
          {subscription && subscription.plan.code !== "FREE" && subscription.status === "ACTIVE" && (
            <button
              className="small-button"
              disabled={cancelSubscription.isPending}
              onClick={handleCancel}
              style={{ marginTop: 16 }}
              type="button"
            >
              {t("set.cancelPlan")}
            </button>
          )}
        </div>
      </section>
    </>
  );
}
