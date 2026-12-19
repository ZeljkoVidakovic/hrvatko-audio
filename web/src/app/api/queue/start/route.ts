import { startQueue } from "@/lib/jobs";
import { refuseCrossSiteWrite } from "@/lib/security";

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  try {
    return Response.json(startQueue());
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not start the queue.";
    return Response.json({ error: message }, { status: 400 });
  }
}
