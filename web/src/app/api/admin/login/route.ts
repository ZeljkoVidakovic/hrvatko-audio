import {
  adminConfigured,
  adminCookie,
  clearLoginFailures,
  clientKey,
  credentialsMatch,
  loginBlocked,
  recordLoginFailure,
  signAdminSession,
} from "@/lib/admin-auth";
import { refuseCrossSiteWrite } from "@/lib/security";

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  if (!adminConfigured()) {
    return Response.json(
      { error: "Admin login is disabled until HRVATKO_ADMIN_USER, HRVATKO_ADMIN_PASSWORD, and HRVATKO_ADMIN_SECRET are set." },
      { status: 503 },
    );
  }
  const key = clientKey(request);
  if (loginBlocked(key)) {
    return Response.json({ error: "Too many failed sign-in attempts. Try again in a minute." }, { status: 429 });
  }
  const body = (await request.json().catch(() => ({}))) as { user?: unknown; password?: unknown };
  const user = typeof body.user === "string" ? body.user : "";
  const password = typeof body.password === "string" ? body.password : "";
  if (!credentialsMatch(user, password)) {
    recordLoginFailure(key);
    return Response.json({ error: "Username or password is incorrect." }, { status: 401 });
  }
  clearLoginFailures(key);
  return Response.json(
    { ok: true },
    { headers: { "Set-Cookie": adminCookie(signAdminSession()), "Cache-Control": "no-store" } },
  );
}
