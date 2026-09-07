import { useMutation } from "@tanstack/react-query";

import { apiRequest } from "./api-client";
import type { Organization, OrganizationSubscription } from "./types";

export function useActivateOrganization() {
  return useMutation({
    mutationFn: (organizationId: string) =>
      apiRequest<Organization>("/api/v1/organizations/active/", {
        method: "PUT",
        body: { organization_id: organizationId },
      }),
  });
}

export function useSubscribeToPlan() {
  return useMutation({
    mutationFn: (planCode: string) =>
      apiRequest<OrganizationSubscription>("/api/v1/billing/subscription/", {
        method: "POST",
        body: { plan_code: planCode },
      }),
  });
}

export function useCancelSubscription() {
  return useMutation({
    mutationFn: () =>
      apiRequest<OrganizationSubscription>("/api/v1/billing/subscription/cancel/", {
        method: "POST",
      }),
  });
}
