let csrf = "",
  workspace = "";
export function configure(token = "", scope = "") {
  csrf = token;
  workspace = scope;
}
export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}
export async function response(path: string, options: RequestInit = {}) {
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (options.body) headers.set("Content-Type", "application/json");
  if (csrf) headers.set("X-CSRF-Token", csrf);
  if (workspace) headers.set("X-Workspace-ID", workspace);
  const result = await fetch("/api" + path, {
    ...options,
    headers,
    credentials: "same-origin",
  });
  if (!result.ok) {
    let value;
    try {
      value = await result.json();
    } catch {
      value = { detail: "The local service could not complete this request." };
    }
    if (
      result.status === 401 &&
      !path.startsWith("/auth/") &&
      path != "/session"
    )
      window.dispatchEvent(new Event("opsrelay-session-expired"));
    throw new ApiError(
      typeof value.detail === "string"
        ? value.detail
        : "Request could not be completed.",
      result.status,
    );
  }
  return result;
}
export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  return (await response(path, options)).json();
}
export function post<T>(path: string, body: unknown = {}) {
  return api<T>(path, { method: "POST", body: JSON.stringify(body) });
}
export function patch<T>(path: string, body: unknown) {
  return api<T>(path, { method: "PATCH", body: JSON.stringify(body) });
}
