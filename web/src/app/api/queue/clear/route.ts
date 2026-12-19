import { clearCompleted } from "@/lib/jobs";
import { refuseCrossSiteWrite } from "@/lib/security";

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  try {
    return Response.json(clearCompleted());
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not clear completed tracks.";
    return Response.json({ error: message }, { status: 400 });
  }
}
