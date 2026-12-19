import { updateYtdlp } from "@/lib/jobs";
import { refuseCrossSiteWrite } from "@/lib/security";

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  try {
    const output = await updateYtdlp();
    return Response.json({ output });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not update yt-dlp.";
    return Response.json({ error: message }, { status: 400 });
  }
}
