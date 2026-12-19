import { closeTab } from "@/lib/jobs";
import { refuseCrossSiteWrite } from "@/lib/security";
import { ensureSession, jsonWithSession } from "@/lib/session";

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  const session = ensureSession(request);
  try {
    const body = (await request.json()) as { tabId?: string; deleteFiles?: boolean };
    if (!body.tabId) throw new Error("Missing tab.");
    return jsonWithSession(request, await closeTab(session.sid, body.tabId, body.deleteFiles === true));
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not close the tab.";
    return jsonWithSession(request, { error: message }, 400);
  }
}
