"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { ensureCsrfCookie } from "./api-client";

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

  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}
