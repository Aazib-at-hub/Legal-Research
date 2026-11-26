const API_BASE = "/api/v1";

export interface AuthSession {
  accessToken: string;
  workspaceId: string;
  email: string;
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  session?: AuthSession | null
): Promise<T> {
  const headers = new Headers(options.headers);
  if (session?.accessToken) {
    headers.set("Authorization", `Bearer ${session.accessToken}`);
  }
  if (session?.workspaceId) {
    headers.set("X-Workspace-Id", session.workspaceId);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const resp = await fetch(`${API_BASE}${path}`, { ...options, headers, credentials: "include" });
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ error: { message: resp.statusText } }));
    throw new Error(err?.error?.message || resp.statusText);
  }
  if (resp.status === 204) return undefined as T;
  return resp.json();
}

export const api = {
  register: (email: string, password: string, full_name: string) =>
    apiFetch<{ user: { id: string; email: string }; personal_workspace_id: string }>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, full_name }),
    }),
  login: (email: string, password: string) =>
    apiFetch<{ access_token: string; user_id: string }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  me: (accessToken: string) =>
    apiFetch<{ id: string; email: string; workspaces: { id: string; name: string; role: string }[] }>(
      "/auth/me",
      {},
      { accessToken, workspaceId: "", email: "" }
    ),
  listDocuments: (session: AuthSession) =>
    apiFetch<{ items: any[] }>("/documents", {}, session),
  uploadDocument: (session: AuthSession, file: File, docType = "judgment") => {
    const fd = new FormData();
    fd.append("files", file);
    fd.append("document_type_hint", docType);
    return apiFetch<{ items: any[] }>("/documents", { method: "POST", body: fd }, session);
  },
  search: (session: AuthSession, query: string) =>
    apiFetch<any>("/search", { method: "POST", body: JSON.stringify({ query }) }, session),
  searchAnswer: (session: AuthSession, query: string) =>
    apiFetch<any>("/search/answer", { method: "POST", body: JSON.stringify({ query }) }, session),
  verifyCitation: (session: AuthSession, citation_text: string, quotation?: string) =>
    apiFetch<any>(
      "/citations/verify",
      {
        method: "POST",
        body: JSON.stringify({ items: [{ client_ref: "ui", citation_text, quotation: quotation || null }] }),
      },
      session
    ),
  coverage: (session: AuthSession) => apiFetch<any>("/coverage", {}, session),
};
