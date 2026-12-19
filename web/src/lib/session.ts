import { randomUUID } from "node:crypto";

export const SESSION_COOKIE = "hrvatko_sid";

export function readSessionId(request: Request): string | null {
  const cookie = request.headers.get("cookie") || "";
  const match = cookie.match(/(?:^|;\s*)hrvatko_sid=([0-9a-f-]{36})/i);
  return match?.[1] ?? null;
}

export function ensureSession(request: Request): { sid: string; setCookie: string | null } {
  const existing = readSessionId(request);
  if (existing) return { sid: existing, setCookie: null };
  const sid = randomUUID();
  return {
    sid,
    setCookie: `${SESSION_COOKIE}=${sid}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000`,
  };
}

export function jsonWithSession(request: Request, body: unknown, status = 200): Response {
  const session = ensureSession(request);
  const headers = new Headers({ "Cache-Control": "no-store" });
  if (session.setCookie) headers.set("Set-Cookie", session.setCookie);
  return Response.json(body, { status, headers });
}

export function sessionIdOrNew(request: Request): string {
  return ensureSession(request).sid;
}
