import { useQuery } from "@tanstack/react-query";

import { apiRequest } from "./api-client";
import type { Membership, User, UserProfile } from "./types";

export function useSession() {
  return useQuery({
    queryKey: ["session"],
    queryFn: () => apiRequest<{ user: User; profile?: UserProfile }>("/api/v1/auth/session/"),
    retry: false,
  });
}

export function useMemberships(enabled: boolean) {
  return useQuery({
    queryKey: ["memberships"],
    queryFn: () => apiRequest<Membership[]>("/api/v1/organizations/memberships/"),
    enabled,
  });
}
