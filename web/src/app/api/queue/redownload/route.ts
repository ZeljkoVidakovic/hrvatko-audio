import { redownloadAnyway } from "@/lib/jobs";
import { refuseCrossSiteWrite } from "@/lib/security";
import { ensureSession, jsonWithSession } from "@/lib/session";

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  const session = ensureSession(request);
  try {
    const body = (await request.json().catch(() => ({}))) as { tabId?: string; trackIds?: unknown };
    const tabId = typeof body.tabId === "string" ? body.tabId : "singles";
    const trackIds = Array.isArray(body.trackIds) ? body.trackIds.filter((id): id is string => typeof id === "string") : [];
    return jsonWithSession(request, redownloadAnyway(session.sid, tabId, trackIds));
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not download those tracks again.";
    return jsonWithSession(request, { error: message }, 400);
  }
}
