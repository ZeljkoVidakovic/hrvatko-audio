import { refuseCrossSiteWrite } from "@/lib/security";
import { ensureSession, jsonWithSession } from "@/lib/session";

export async function tabAction(
  request: Request,
  action: (sid: string, tabId: string) => unknown | Promise<unknown>,
) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  const session = ensureSession(request);
  try {
    const body = (await request.json().catch(() => ({}))) as { tabId?: string; deleteFiles?: boolean };
    const tabId = typeof body.tabId === "string" ? body.tabId : "singles";
    const result = await action(session.sid, tabId);
    return jsonWithSession(request, result);
  } catch (error) {
    const message = error instanceof Error ? error.message : "Request failed.";
    return jsonWithSession(request, { error: message }, 400);
  }
}
