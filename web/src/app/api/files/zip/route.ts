import { connection } from "next/server";
import { resolveTabZip } from "@/lib/jobs";
import { ensureSession } from "@/lib/session";
import { buildZip } from "@/lib/zip";

export async function GET(request: Request) {
  await connection();
  const session = ensureSession(request);
  const tabId = new URL(request.url).searchParams.get("tabId") || "";
  if (!tabId || tabId.includes("..") || tabId.includes("/") || tabId.includes("\\")) {
    return Response.json({ error: "Choose a queue tab to download." }, { status: 400 });
  }
  const files = resolveTabZip(session.sid, tabId);
  if (files.length < 1) {
    return Response.json({ error: "No completed files are ready in this tab." }, { status: 404 });
  }
  const zip = buildZip(files);
  const headers = new Headers({
    "Content-Type": "application/zip",
    "Content-Disposition": `attachment; filename="hrvatko-${tabId.replace(/[^a-zA-Z0-9_-]/g, "_")}.zip"`,
    "Cache-Control": "no-store",
  });
  if (session.setCookie) headers.set("Set-Cookie", session.setCookie);
  return new Response(new Uint8Array(zip), { headers });
}
