const TOKEN_KEY = "hyperflow-demo-session";
const apiBase = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export function getDemoToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function demoSocketProtocols(): string[] | undefined {
  const token = getDemoToken();
  return token ? ["hyperflow-demo", `bearer.${token}`] : undefined;
}

export async function authorizedFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const token = getDemoToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(input, { ...init, headers });
  if (response.status === 401 && token) {
    sessionStorage.removeItem(TOKEN_KEY);
    window.dispatchEvent(new Event("hyperflow-demo-session-expired"));
  }
  return response;
}

export async function getDemoAuthConfig(): Promise<boolean> {
  const response = await fetch(`${apiBase}/auth/config`);
  if (!response.ok) throw new Error("Could not check demo access settings.");
  const payload = await response.json() as { required?: boolean };
  return Boolean(payload.required);
}

export async function loginToDemo(password: string): Promise<void> {
  const response = await fetch(`${apiBase}/auth/login`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password }),
  });
  const payload = await response.json().catch(() => ({})) as { token?: string; detail?: string };
  if (!response.ok || !payload.token) throw new Error(payload.detail || "Could not sign in to the demo.");
  sessionStorage.setItem(TOKEN_KEY, payload.token);
}

export function logoutOfDemo(): void {
  sessionStorage.removeItem(TOKEN_KEY);
  window.dispatchEvent(new Event("hyperflow-demo-session-expired"));
}
