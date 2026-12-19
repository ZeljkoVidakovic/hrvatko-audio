import { clearCookies, saveCookies, snapshot } from "@/lib/jobs";
import { refuseCrossSiteWrite } from "@/lib/security";
import { ensureSession, jsonWithSession } from "@/lib/session";

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  const session = ensureSession(request);
  try {
    const contentType = request.headers.get("content-type") || "";
    let text = "";
    if (contentType.includes("multipart/form-data")) {
      const form = await request.formData();
      const file = form.get("file");
      if (!(file instanceof File)) throw new Error("Choose a cookies.txt file.");
      text = await file.text();
    } else {
      const body = (await request.json()) as { text?: string };
      text = typeof body.text === "string" ? body.text : "";
    }
    return jsonWithSession(request, saveCookies(session.sid, text));
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not save cookies.";
    return jsonWithSession(request, { error: message }, 400);
  }
}

export async function DELETE(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  const session = ensureSession(request);
  return jsonWithSession(request, clearCookies(session.sid) ?? snapshot(session.sid));
}
