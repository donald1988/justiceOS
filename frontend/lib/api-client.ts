// Empty by default: requests go through the Next.js rewrite proxy at the frontend's own
// origin (see next.config.ts), keeping the session cookie same-site in the browser.
const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";

// Set by the I18nProvider; lets the API localize reference data (professional types, etc.).
let requestLanguage = "en";

export function setRequestLanguage(language: string): void {
  requestLanguage = language;
}

export class ApiError extends Error {
  status: number;
  detail: unknown;
  /** Machine-readable reason when the API gives one (e.g. "mfa_required"). */
  code: string | undefined;

  constructor(status: number, detail: unknown, code?: string) {
    super(typeof detail === "string" ? detail : "Request failed");
    this.status = status;
    this.detail = detail;
    this.code = code;
  }
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

/** Flattens either a `{detail: "..."}` payload or a DRF field-error dict into a readable string. */
export function formatApiErrorDetail(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object") {
    const record = detail as Record<string, unknown>;
    if (typeof record.detail === "string") return record.detail;
    const messages = Object.values(record).flatMap((value) =>
      Array.isArray(value) ? value.map(String) : [String(value)]
    );
    if (messages.length > 0) return messages.join(" ");
  }
  return "Something went wrong.";
}

/** Bootstraps the csrftoken cookie; must be called before the first mutating request. */
export async function ensureCsrfCookie(): Promise<void> {
  await fetch(`${API_BASE_URL}/api/v1/auth/csrf/`, { credentials: "include" });
}

type RequestOptions = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  isFormData?: boolean;
};

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, isFormData = false } = options;
  const headers: Record<string, string> = { "Accept-Language": requestLanguage };
  if (!isFormData) headers["Content-Type"] = "application/json";
  if (method !== "GET") {
    const csrfToken = readCookie("csrftoken");
    if (csrfToken) headers["X-CSRFToken"] = csrfToken;
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    credentials: "include",
    body: body === undefined ? undefined : isFormData ? (body as FormData) : JSON.stringify(body),
  });

  if (response.status === 204) return undefined as T;

  const contentType = response.headers.get("content-type") ?? "";
  const payload = contentType.includes("application/json") ? await response.json() : undefined;

  if (!response.ok) {
    throw new ApiError(
      response.status,
      payload?.detail ?? payload ?? response.statusText,
      typeof payload?.code === "string" ? payload.code : undefined
    );
  }
  return payload as T;
}
