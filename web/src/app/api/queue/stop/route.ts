import { stopQueue } from "@/lib/jobs";
import { refuseCrossSiteWrite } from "@/lib/security";

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  return Response.json(stopQueue());
}
