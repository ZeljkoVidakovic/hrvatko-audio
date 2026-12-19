import { connection } from "next/server";
import { adminConfigured, requestIsAdmin } from "@/lib/admin-auth";
import { loadAdminSettings, saveAdminSettings } from "@/lib/runtime-store";
import { refuseCrossSiteWrite } from "@/lib/security";

function guard(request: Request): Response | null {
  if (!adminConfigured()) {
    return Response.json({ error: "Admin login is not configured." }, { status: 503 });
  }
  if (!requestIsAdmin(request)) {
    return Response.json({ error: "Sign in as admin first." }, { status: 401 });
  }
  return null;
}

export async function GET(request: Request) {
  await connection();
  const blocked = guard(request);
  if (blocked) return blocked;
  return Response.json({ settings: loadAdminSettings() }, { headers: { "Cache-Control": "no-store" } });
}

export async function POST(request: Request) {
  const blockedWrite = refuseCrossSiteWrite(request);
  if (blockedWrite) return blockedWrite;
  const blocked = guard(request);
  if (blocked) return blocked;
  try {
    const body = (await request.json()) as { maxDownloadsPerSession?: unknown };
    const settings = saveAdminSettings(body);
    return Response.json({ settings }, { headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not save settings.";
    return Response.json({ error: message }, { status: 400 });
  }
}
