import { clearAdminCookie } from "@/lib/admin-auth";
import { refuseCrossSiteWrite } from "@/lib/security";

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  return Response.json({ ok: true }, { headers: { "Set-Cookie": clearAdminCookie(), "Cache-Control": "no-store" } });
}
