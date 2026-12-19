import { readFile } from "node:fs/promises";
import { connection } from "next/server";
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
  const data = await readFile(file.path);
  const headers = new Headers({
    "Content-Type": "application/octet-stream",
    "Content-Disposition": `attachment; filename="${file.fileName.replace(/[^\x20-\x7E]/g, "_").replace(/"/g, "")}"; filename*=UTF-8''${encodeURIComponent(file.fileName)}`,
    "Cache-Control": "no-store",
  });
  if (session.setCookie) headers.set("Set-Cookie", session.setCookie);
  return new Response(data, { headers });
}
