const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("devmind_access_token");
}

export function setTokens(access: string, refresh: string) {
  window.localStorage.setItem("devmind_access_token", access);
  window.localStorage.setItem("devmind_refresh_token", refresh);
}

export function clearTokens() {
  window.localStorage.removeItem("devmind_access_token");
  window.localStorage.removeItem("devmind_refresh_token");
}

export function isLoggedIn(): boolean {
  return !!getAccessToken();
}

export interface CurrentUser {
  id: string;
  email: string;
  full_name: string | null;
  role: string;
  organization_id: string;
}

export async function login(email: string, password: string): Promise<{ ok: boolean; error?: string }> {
  const res = await fetch(`${API_URL}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    return { ok: false, error: body.detail || "Login failed" };
  }
  const data = await res.json();
  setTokens(data.access_token, data.refresh_token);
  return { ok: true };
}

export async function register(
  email: string,
  password: string,
  organizationName: string,
  fullName?: string
): Promise<{ ok: boolean; error?: string }> {
  const res = await fetch(`${API_URL}/api/v1/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password, organization_name: organizationName, full_name: fullName }),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    return { ok: false, error: body.detail || "Registration failed" };
  }
  const data = await res.json();
  setTokens(data.access_token, data.refresh_token);
  return { ok: true };
}

export async function getCurrentUser(): Promise<CurrentUser | null> {
  const res = await apiFetch("/api/v1/auth/me");
  if (!res.ok) return null;
  return res.json();
}

export interface Citation {
  type: string;
  id: string;
  score: number;
}

/**
 * Streams a chat answer via SSE. Yields text chunks as they arrive.
 * Citations aren't sent over the stream in this MVP (they're attached to
 * the persisted message server-side) — a `citations` event type can be
 * added to the backend's event_stream() once the UI needs to render them
 * incrementally rather than as a final summary line.
 */
export async function* streamChat(
  question: string,
  repositoryId: string | null,
  sessionId: string | null
): AsyncGenerator<string> {
  const token = getAccessToken();
  const response = await fetch(`${API_URL}/api/v1/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      question,
      repository_id: repositoryId,
      session_id: sessionId,
    }),
  });

  if (!response.ok || !response.body) {
    throw new Error(`Chat request failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const events = buffer.split("\n\n");
    buffer = events.pop() || "";

    for (const evt of events) {
      const line = evt.trim();
      if (line.startsWith("data:") && !line.startsWith("event:")) {
        yield line.slice(5).trim();
      }
    }
  }
}

export async function apiFetch(path: string, init?: RequestInit) {
  const token = getAccessToken();
  return fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers || {}),
    },
  });
}
