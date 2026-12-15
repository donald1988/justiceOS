"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { ApiError, ensureCsrfCookie } from "./api-client";
import { I18nProvider } from "./i18n";
import { SearchContextProvider } from "./search-context";

// Retry only when the API is unreachable or failing (still starting up, restarting, 5xx), with
// backoff up to ~30s in total. Real answers such as 401/403/404 are never retried.
function retryUnavailable(failureCount: number, error: unknown) {
  if (failureCount >= 5) return false;
  if (error instanceof ApiError) return error.status >= 500;
  return true; // network error: the server isn't reachable yet
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { retry: retryUnavailable, refetchOnWindowFocus: false } },
      })
  );

  useEffect(() => {
    void ensureCsrfCookie();
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <I18nProvider>
        <SearchContextProvider>{children}</SearchContextProvider>
      </I18nProvider>
    </QueryClientProvider>
  );
}
