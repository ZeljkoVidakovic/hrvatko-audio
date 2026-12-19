import { readFile } from "node:fs/promises";
import { connection } from "next/server";
import { resolveDownload } from "@/lib/jobs";

export async function GET(
  _request: Request,
  context: { params: Promise<{ trackId: string }> },
) {
  await connection();
  const { trackId } = await context.params;
  const file = resolveDownload(trackId);
  if (!file) {
    return Response.json({ error: "That file is not ready." }, { status: 404 });
  }
  const data = await readFile(file.path);
  return new Response(data, {
    headers: {
      "Content-Type": "application/octet-stream",
      "Content-Disposition": `attachment; filename="${file.fileName.replace(/[^\x20-\x7E]/g, "_").replace(/"/g, "")}"; filename*=UTF-8''${encodeURIComponent(file.fileName)}`,
      "Cache-Control": "no-store",
    },
  });
}
