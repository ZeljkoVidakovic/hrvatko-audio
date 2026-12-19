import { adminConfigured, requestIsAdmin } from "@/lib/admin-auth";
import { refuseCrossSiteWrite } from "@/lib/security";
import { loadSiteConfig, publicSiteConfig, resetSiteConfig, saveSiteConfig, type SiteConfig } from "@/lib/site-config";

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
  const blocked = guard(request);
  if (blocked) return blocked;
  return Response.json({ config: loadSiteConfig(), preview: publicSiteConfig() }, { headers: { "Cache-Control": "no-store" } });
}

export async function PUT(request: Request) {
  const blockedWrite = refuseCrossSiteWrite(request);
  if (blockedWrite) return blockedWrite;
  const blocked = guard(request);
  if (blocked) return blocked;
  try {
    const body = (await request.json()) as Partial<SiteConfig>;
    const config = saveSiteConfig(body);
    return Response.json({ config, preview: publicSiteConfig(config) });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not save settings.";
    return Response.json({ error: message }, { status: 400 });
  }
}

export async function DELETE(request: Request) {
  const blockedWrite = refuseCrossSiteWrite(request);
  if (blockedWrite) return blockedWrite;
  const blocked = guard(request);
  if (blocked) return blocked;
  const config = resetSiteConfig();
  return Response.json({ config, preview: publicSiteConfig(config) });
}
