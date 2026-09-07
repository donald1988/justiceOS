import { useMutation } from "@tanstack/react-query";

import { apiRequest } from "./api-client";
import type { Organization } from "./types";

export function useActivateOrganization() {
  return useMutation({
    mutationFn: (organizationId: string) =>
      apiRequest<Organization>("/api/v1/organizations/active/", {
        method: "PUT",
        body: { organization_id: organizationId },
      }),
  });
}
