import { connection } from "next/server";
import { discoverUrls } from "@/lib/jobs";
import { parseAnyUrls, refuseCrossSiteWrite } from "@/lib/security";
import { ensureSession, jsonWithSession } from "@/lib/session";

export async function POST(request: Request) {
  await connection();
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  const session = ensureSession(request);
  try {
    const body = (await request.json()) as { urls?: string };
    const urls = parseAnyUrls(typeof body.urls === "string" ? body.urls : "");
    const result = await discoverUrls(session.sid, urls);
    return jsonWithSession(request, result);
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not search for videos.";
    return jsonWithSession(request, { error: message }, 400);
  }
}
