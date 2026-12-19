import { testSignIn } from "@/lib/jobs";
import { refuseCrossSiteWrite } from "@/lib/security";
import { ensureSession, jsonWithSession } from "@/lib/session";

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  const session = ensureSession(request);
  try {
    return jsonWithSession(request, await testSignIn(session.sid));
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not test sign-in.";
    return jsonWithSession(request, { error: message }, 400);
  }
}
