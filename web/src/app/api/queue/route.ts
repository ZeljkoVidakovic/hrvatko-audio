import { connection } from "next/server";
import { addUrls, configure, snapshot } from "@/lib/jobs";
import {
  isAllowedBrowser,
  isAllowedFormat,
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
      browser?: unknown;
      useArchive?: unknown;
      concurrency?: unknown;
    };
    if (
      isAllowedFormat(body.format) ||
      isAllowedBrowser(body.browser) ||
      typeof body.useArchive === "boolean" ||
      typeof body.concurrency === "number"
    ) {
      configure(session.sid, {
        format: isAllowedFormat(body.format) ? body.format : undefined,
        browser: isAllowedBrowser(body.browser) ? body.browser : undefined,
        useArchive: typeof body.useArchive === "boolean" ? body.useArchive : undefined,
        concurrency: typeof body.concurrency === "number" ? body.concurrency : undefined,
      });
    }
    if (typeof body.urls === "string") {
      const urls = parseYouTubeUrls(body.urls);
      const result = await addUrls(session.sid, urls);
      return jsonWithSession(request, result.snapshot);
    }
    return jsonWithSession(request, snapshot(session.sid));
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not update the queue.";
    return jsonWithSession(request, { error: message }, 400);
  }
}
