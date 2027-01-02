import { refreshCookie, setOfflineOwner } from "../../public/revision/store.js";

export type Language = "en" | "si";
export type Account = {
  id: number;
  email: string;
  preferred_language: Language;
  role: "student" | "teacher" | "admin";
};
export type AccountSession = { account: Account; access_token: string; expires_in: number };
export type Subject = { id: number; slug: string; name_en: string; name_si: string };
export type Citation = {
  chunk_id: number;
  document_id: number;
  book: string;
  chapter: string | null;
  section: string | null;
  pdf_page: number;
  printed_page: string | null;
  quote: string;
};

let tokens: AccountSession | null = null;
let rotating: Promise<AccountSession | null> | null = null;

export function storeSession(session: AccountSession | null) {
  tokens = session;
}

export async function restoreSession(): Promise<AccountSession | null> {
  if (tokens) return tokens;
  if (!rotating) {
    rotating = refreshCookie()
      .then(async (response) => {
        tokens = response.ok ? await response.json() as AccountSession : null;
        if (response.status === 401) setOfflineOwner(null);
        return tokens;
      })
      .finally(() => { rotating = null; });
  }
  return rotating;
}

export async function api(path: string, init?: RequestInit): Promise<Response> {
  const headers = new Headers(init?.headers);
  const send = (token: string) => {
    headers.set("Authorization", "Bearer " + token);
    return fetch("/api" + path, { ...init, headers });
  };
  const session = await restoreSession();
  if (!session) return new Response(null, { status: 401 });
  const first = await send(session.access_token);
  if (first.status !== 401) return first;
  if (tokens?.access_token === session.access_token) storeSession(null);
  const refreshed = await restoreSession();
  return refreshed ? send(refreshed.access_token) : first;
}

export function apiJson(path: string, method: "POST" | "PUT", body: object, signal?: AbortSignal) {
  return api(path, {
    method, signal,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function* events(response: Response) {
  if (!response.ok || !response.body) throw new Error(String(response.status));
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) return;
      buffer += decoder.decode(value, { stream: true });
      let end = buffer.indexOf("\n\n");
      while (end >= 0) {
        const frame = buffer.slice(0, end);
        buffer = buffer.slice(end + 2);
        const name = frame.split("\n").find((line) => line.startsWith("event: "))?.slice(7);
        const data = frame.split("\n").find((line) => line.startsWith("data: "))?.slice(6);
        if (name && data) yield { name, data: JSON.parse(data) as unknown };
        end = buffer.indexOf("\n\n");
      }
    }
  } finally {
    await reader.cancel().catch(() => undefined);
  }
}
