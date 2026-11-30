"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { ensureCsrfCookie } from "./api-client";
import { I18nProvider } from "./i18n";
import { SearchContextProvider } from "./search-context";

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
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
