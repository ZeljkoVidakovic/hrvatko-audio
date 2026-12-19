import { adminConfigured, requestIsAdmin } from "@/lib/admin-auth";
import { refuseCrossSiteWrite } from "@/lib/security";
import { publicSiteConfig, saveCustomBarcode } from "@/lib/site-config";

export async function POST(request: Request) {
  const blockedWrite = refuseCrossSiteWrite(request);
  if (blockedWrite) return blockedWrite;
  if (!adminConfigured()) return Response.json({ error: "Admin login is not configured." }, { status: 503 });
  if (!requestIsAdmin(request)) return Response.json({ error: "Sign in as admin first." }, { status: 401 });
  try {
    const form = await request.formData();
    const file = form.get("file");
    if (!(file instanceof File)) throw new Error("Choose a barcode image to upload.");
    const bytes = Buffer.from(await file.arrayBuffer());
    const config = saveCustomBarcode(file.name, bytes);
    return Response.json({ config, preview: publicSiteConfig(config) });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not save the barcode.";
    return Response.json({ error: message }, { status: 400 });
  }
}
