import { retryFailed } from "@/lib/jobs";
import { refuseCrossSiteWrite } from "@/lib/security";

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  try {
    return Response.json(retryFailed());
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not retry failed tracks.";
    return Response.json({ error: message }, { status: 400 });
  }
}
