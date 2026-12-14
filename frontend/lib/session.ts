import { useQuery } from "@tanstack/react-query";

import { apiRequest } from "./api-client";
import type { Membership, PlatformRole, User, UserProfile } from "./types";

/** Where a JusticeOS team member starts: the platform dashboard, or the verification queue for
 * reviewers. Null for everyone else (firm members and clients). */
export function staffHome(roles: PlatformRole[] | undefined): string | null {
  if (!roles?.length) return null;
  return roles.includes("platform_auditor") ? "/staff/insights" : "/staff/verification";
}

export function useSession() {
  return useQuery({
    queryKey: ["session"],
    queryFn: () => apiRequest<{ user: User; profile?: UserProfile }>("/api/v1/auth/session/"),
    retry: false,
  });
}

/** The sign-in URL that brings the person back to the page they were trying to open. */
export function signInPathForCurrentPage(): string {
  if (typeof window === "undefined") return "/login";
  const here = window.location.pathname + window.location.search;
  return here === "/" || here.startsWith("/login") ? "/login" : `/login?next=${encodeURIComponent(here)}`;
}

export function useMemberships(enabled: boolean) {
  return useQuery({
    queryKey: ["memberships"],
    queryFn: () => apiRequest<Membership[]>("/api/v1/organizations/memberships/"),
    enabled,
  });
}
