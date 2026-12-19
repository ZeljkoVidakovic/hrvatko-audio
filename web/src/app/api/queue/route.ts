import { connection } from "next/server";
import { addDiscovered, addUrls, configure, snapshot } from "@/lib/jobs";
import {
  isAllowedBrowser,
  isAllowedFormat,
  isAllowedMode,
  isAllowedVideoQuality,
  parseAnyUrls,
  parseYouTubeUrls,
  refuseCrossSiteWrite,
} from "@/lib/security";
import { ensureSession, jsonWithSession } from "@/lib/session";

export async function GET(request: Request) {
  await connection();
  const session = ensureSession(request);
  return jsonWithSession(request, snapshot(session.sid));
}

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  const session = ensureSession(request);
  try {
    const body = (await request.json()) as {
      urls?: string;
      format?: unknown;
      videoQuality?: unknown;
      browser?: unknown;
      useArchive?: unknown;
      concurrency?: unknown;
      mode?: unknown;
      videos?: unknown;
    };
    if (
      isAllowedFormat(body.format) ||
      isAllowedVideoQuality(body.videoQuality) ||
      isAllowedBrowser(body.browser) ||
      typeof body.useArchive === "boolean" ||
      typeof body.concurrency === "number"
    ) {
      configure(session.sid, {
        format: isAllowedFormat(body.format) ? body.format : undefined,
        videoQuality: isAllowedVideoQuality(body.videoQuality) ? body.videoQuality : undefined,
        browser: isAllowedBrowser(body.browser) ? body.browser : undefined,
        useArchive: typeof body.useArchive === "boolean" ? body.useArchive : undefined,
        concurrency: typeof body.concurrency === "number" ? body.concurrency : undefined,
      });
    }
    if (Array.isArray(body.videos)) {
      const result = addDiscovered(
        session.sid,
        body.videos as Array<Record<string, unknown>>,
        isAllowedVideoQuality(body.videoQuality) ? body.videoQuality : undefined,
      );
      return jsonWithSession(request, result.snapshot);
    }
    if (typeof body.urls === "string") {
      const mode = isAllowedMode(body.mode) ? body.mode : "music";
      const urls = mode === "anywhere" ? parseAnyUrls(body.urls) : parseYouTubeUrls(body.urls);
      const result = await addUrls(session.sid, urls, mode === "anywhere" ? "video" : mode);
      return jsonWithSession(request, result.snapshot);
    }
    return jsonWithSession(request, snapshot(session.sid));
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not update the queue.";
    return jsonWithSession(request, { error: message }, 400);
  }
}
