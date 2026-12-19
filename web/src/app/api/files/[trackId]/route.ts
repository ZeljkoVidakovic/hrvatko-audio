import { connection } from "next/server";
import { streamFileResponse } from "@/lib/file-download";
import { resolveDownload } from "@/lib/jobs";
import { ensureSession } from "@/lib/session";

export async function GET(
  request: Request,
  context: { params: Promise<{ trackId: string }> },
) {
  await connection();
  const session = ensureSession(request);
  const { trackId } = await context.params;
  const file = resolveDownload(session.sid, trackId);
  if (!file) {
    return Response.json({ error: "That file is not ready." }, { status: 404 });
  }
  const headers = new Headers();
  if (session.setCookie) headers.set("Set-Cookie", session.setCookie);
  return streamFileResponse({
    path: file.path,
    fileName: file.fileName,
    request,
    extraHeaders: headers,
  });
}
