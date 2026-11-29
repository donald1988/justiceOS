"use client";

import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { UserCheck, UserPlus } from "lucide-react";

import { apiRequest, ApiError, formatApiErrorDetail } from "@/lib/api-client";
import { useCancelSubscription, useCreateTeamMember, useSubscribeToPlan } from "@/lib/mutations";
import { useMemberships } from "@/lib/session";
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
  const [billingError, setBillingError] = useState<string | null>(null);
  const [teamError, setTeamError] = useState<string | null>(null);
  const [inquiryError, setInquiryError] = useState<string | null>(null);
  const [acceptingInquiryId, setAcceptingInquiryId] = useState<string | null>(null);
  const [newMemberFirstName, setNewMemberFirstName] = useState("");
  const [newMemberLastName, setNewMemberLastName] = useState("");
  const [newMemberEmail, setNewMemberEmail] = useState("");
  const [newMemberRoleId, setNewMemberRoleId] = useState("");
  const membershipsQuery = useMemberships(true);
  const professionalQuery = useQuery({
    queryKey: ["professional-me"],
    queryFn: () => apiRequest<LegalProfessional>("/api/v1/professionals/me/"),
  });
  const [listingError, setListingError] = useState<string | null>(null);
  const [isSavingListing, setIsSavingListing] = useState(false);
  const [bio, setBio] = useState("");
  const [yearsOfExperience, setYearsOfExperience] = useState("");
  const [publicLocation, setPublicLocation] = useState("");
  const [isPublicListed, setIsPublicListed] = useState(false);
  const [jurisdictionId, setJurisdictionId] = useState("");

  const jurisdictionsQuery = useQuery({
    queryKey: ["jurisdictions"],
    queryFn: () => apiRequest<Jurisdiction[]>("/api/v1/jurisdictions/"),
  });
  // States only: the catalog also holds "US" and "US-FED", which aren't states a
  // directory visitor would search by.
  const states = jurisdictionsQuery.data?.filter((j) => j.parent && j.code !== "US-FED") ?? [];

  useEffect(() => {
    if (!professionalQuery.data) return;
    setBio(professionalQuery.data.bio);
    setYearsOfExperience(professionalQuery.data.years_of_experience?.toString() ?? "");
    setPublicLocation(professionalQuery.data.public_location);
    setIsPublicListed(professionalQuery.data.is_public_listed);
    setJurisdictionId(professionalQuery.data.default_jurisdiction?.id ?? "");
  }, [professionalQuery.data]);

  const inquiriesQuery = useQuery({
    queryKey: ["directory-inquiries"],
    queryFn: () => apiRequest<DirectoryInquiry[]>("/api/v1/professionals/directory/inquiries/"),
    enabled: Boolean(professionalQuery.data),
  });

  async function handleSaveListing() {
    setListingError(null);
    setIsSavingListing(true);
    try {
      await apiRequest("/api/v1/professionals/me/", {
        method: "PATCH",
        body: {
          bio,
          years_of_experience: yearsOfExperience ? Number(yearsOfExperience) : null,
          public_location: publicLocation,
          is_public_listed: isPublicListed,
          default_jurisdiction_id: jurisdictionId || null,
        },
      });
      await queryClient.invalidateQueries({ queryKey: ["professional-me"] });
    } catch (error) {
      setListingError(
        error instanceof ApiError ? formatApiErrorDetail(error.detail) : "Could not save listing."
      );
    } finally {
      setIsSavingListing(false);
    }
  }

  async function handleAcceptInquiry(inquiryId: string) {
    setInquiryError(null);
    setAcceptingInquiryId(inquiryId);
    try {
      await apiRequest(`/api/v1/professionals/directory/inquiries/${inquiryId}/accept/`, {
        method: "POST",
      });
      await queryClient.invalidateQueries({ queryKey: ["directory-inquiries"] });
      await queryClient.invalidateQueries({ queryKey: ["clients"] });
    } catch (error) {
      setInquiryError(
        error instanceof ApiError ? formatApiErrorDetail(error.detail) : "Could not accept inquiry."
      );
    } finally {
      setAcceptingInquiryId(null);
    }
  }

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
      setTeamError(error instanceof ApiError ? String(error.detail) : "Could not add team member.");
    }
  }
  const professional = professionalQuery.data;
  const subscription = subscriptionQuery.data;

  function formatPrice(plan: SubscriptionPlan): string {
    if (plan.price_cents === 0) return plan.code === "ENTERPRISE" ? "Contact sales" : "Free";
    return `$${(plan.price_cents / 100).toFixed(0)}/${plan.billing_interval === "MONTH" ? "mo" : "yr"}`;
  }

  async function handleSubscribe(planCode: string) {
    setBillingError(null);
    try {
      await subscribeToPlan.mutateAsync(planCode);
      await queryClient.invalidateQueries({ queryKey: ["billing-subscription"] });
    } catch (error) {
      setBillingError(error instanceof ApiError ? String(error.detail) : "Could not change plan.");
    }
  }

  async function handleCancel() {
    setBillingError(null);
    try {
      await cancelSubscription.mutateAsync();
      await queryClient.invalidateQueries({ queryKey: ["billing-subscription"] });
    } catch (error) {
      setBillingError(error instanceof ApiError ? String(error.detail) : "Could not cancel plan.");
    }
  }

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

            <label className="field-label" htmlFor="bio">
              Bio
            </label>
            <textarea
              className="text-input"
              id="bio"
              onChange={(event) => setBio(event.target.value)}
              rows={3}
              value={bio}
            />

            <label className="field-label" htmlFor="years">
              Years of experience
            </label>
            <input
              className="text-input"
              id="years"
              min={0}
              onChange={(event) => setYearsOfExperience(event.target.value)}
              type="number"
              value={yearsOfExperience}
            />

            <label className="field-label" htmlFor="practice-state">
              Practice state
            </label>
            <select
              className="text-input"
              id="practice-state"
              onChange={(event) => setJurisdictionId(event.target.value)}
              value={jurisdictionId}
            >
              <option value="">Not set</option>
              {states.map((state) => (
                <option key={state.id} value={state.id}>
                  {state.display_name}
                </option>
              ))}
            </select>

            <label className="field-label" htmlFor="public-location">
              Location shown publicly
            </label>
            <input
              className="text-input"
              id="public-location"
              onChange={(event) => setPublicLocation(event.target.value)}
              placeholder="e.g. Downtown Los Angeles office"
              value={publicLocation}
            />

            <label className="field-label" htmlFor="public-listed" style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <input
                checked={isPublicListed}
                id="public-listed"
                onChange={(event) => setIsPublicListed(event.target.checked)}
                style={{ width: "auto" }}
                type="checkbox"
              />
              List me in the public JusticeOS directory
            </label>

            {listingError && <p className="field-error">{listingError}</p>}
            <button
              className="small-button primary"
              disabled={isSavingListing}
              onClick={handleSaveListing}
              style={{ marginTop: 12 }}
              type="button"
            >
              {isSavingListing ? "Saving..." : "Save profile"}
            </button>
          </div>
        </section>
      </section>

      {inquiriesQuery.data && inquiriesQuery.data.length > 0 && (
        <section className="panel matters-panel" style={{ marginTop: 24 }}>
          <div className="panel-heading">
            <h2>Directory inquiries</h2>
          </div>
          {inquiryError && <p className="field-error" style={{ padding: "0 24px" }}>{inquiryError}</p>}
          <div className="matter-list">
            {inquiriesQuery.data.map((inquiry) => (
              <article className="matter-row" key={inquiry.id} style={{ gridTemplateColumns: "minmax(0,1fr) auto" }}>
                <div className="matter-info">
                  <strong>
                    {inquiry.name} <small>({inquiry.email}{inquiry.phone ? `, ${inquiry.phone}` : ""})</small>
                  </strong>
                  <span>{inquiry.message}</span>
                </div>
                <span className="due" style={{ gap: 10 }}>
                  {new Date(inquiry.created_at).toLocaleDateString()}
                  {inquiry.is_accepted ? (
                    <span className="status-pill confirmed">Client</span>
                  ) : inquiry.can_accept ? (
                    <button
                      className="small-button primary"
                      disabled={acceptingInquiryId === inquiry.id}
                      onClick={() => handleAcceptInquiry(inquiry.id)}
                      type="button"
                    >
                      <UserCheck size={14} aria-hidden="true" />{" "}
                      {acceptingInquiryId === inquiry.id ? "Accepting..." : "Accept as client"}
                    </button>
                  ) : null}
                </span>
              </article>
            ))}
          </div>
        </section>
      )}

      {isFirm && (
        <section className="panel matters-panel" style={{ marginTop: 24 }}>
          <div className="panel-heading">
            <h2>Team</h2>
          </div>
          <div className="settings-body">
            <p className="subtle">
              Add lawyers directly under {organization?.name}. They get immediate access and set
              their own password the first time they sign in.
            </p>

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
                placeholder="First name"
                value={newMemberFirstName}
              />
              <input
                className="text-input"
                onChange={(event) => setNewMemberLastName(event.target.value)}
                placeholder="Last name"
                value={newMemberLastName}
              />
              <input
                className="text-input"
                onChange={(event) => setNewMemberEmail(event.target.value)}
                placeholder="Email"
                type="email"
                value={newMemberEmail}
              />
              <select
                className="text-input"
                onChange={(event) => setNewMemberRoleId(event.target.value)}
                value={newMemberRoleId}
              >
                <option value="">Select role...</option>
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
                {createTeamMember.isPending ? "Adding..." : "Add lawyer"}
              </button>
            </div>
            {teamError && <p className="field-error">{teamError}</p>}
          </div>
        </section>
      )}

      <section className="panel matters-panel" style={{ marginTop: 24 }}>
        <div className="panel-heading">
          <h2>Billing &amp; plan</h2>
        </div>
        <div className="settings-body">
          {subscription && (
            <p className="subtle">
              Current plan: <strong>{subscription.plan.name}</strong> (
              <span className={`status-pill ${subscription.status === "ACTIVE" ? "approved" : "needs-review"}`}>
                {subscription.status}
              </span>
              ) &middot; Seats used: {subscription.seats_used ?? "-"}
              {subscription.plan.seat_limit !== null ? ` / ${subscription.plan.seat_limit}` : " (unlimited)"}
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
                  <li>{plan.seat_limit === null ? "Unlimited seats" : `${plan.seat_limit} seats`}</li>
                  <li>{plan.matter_limit === null ? "Unlimited active matters" : `${plan.matter_limit} active matters`}</li>
                </ul>
                {subscription?.plan.code === plan.code ? (
                  <button className="small-button" disabled type="button">
                    Current plan
                  </button>
                ) : (
                  <button
                    className="small-button primary"
                    disabled={subscribeToPlan.isPending}
                    onClick={() => handleSubscribe(plan.code)}
                    type="button"
                  >
                    {plan.code === "ENTERPRISE" ? "Contact sales" : "Choose plan"}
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
              Cancel and downgrade to Free
            </button>
          )}
        </div>
      </section>
    </>
  );
}
