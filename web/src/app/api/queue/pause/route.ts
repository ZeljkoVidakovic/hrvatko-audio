import { pauseQueue, resumeQueue, snapshot } from "@/lib/jobs";
import { refuseCrossSiteWrite } from "@/lib/security";

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  const current = snapshot();
  return Response.json(current.paused ? resumeQueue() : pauseQueue());
}
