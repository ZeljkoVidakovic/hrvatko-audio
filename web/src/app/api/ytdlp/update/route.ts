import { updateYtdlp } from "@/lib/jobs";
import { refuseCrossSiteWrite } from "@/lib/security";
import { ensureSession, jsonWithSession } from "@/lib/session";

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  const session = ensureSession(request);
  try {
    const output = await updateYtdlp(session.sid);
    return jsonWithSession(request, { output });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not update yt-dlp.";
    return jsonWithSession(request, { error: message }, 400);
  }
}
