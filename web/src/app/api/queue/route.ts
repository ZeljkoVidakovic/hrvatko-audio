import { connection } from "next/server";
import { addUrls, configure, snapshot } from "@/lib/jobs";
import {
  isAllowedBrowser,
  isAllowedFormat,
  parseYouTubeUrls,
  refuseCrossSiteWrite,
} from "@/lib/security";

export async function GET() {
  await connection();
  return Response.json(snapshot());
}

export async function POST(request: Request) {
  const blocked = refuseCrossSiteWrite(request);
  if (blocked) return blocked;
  try {
    const body = (await request.json()) as {
      urls?: string;
      format?: unknown;
      browser?: unknown;
      useArchive?: unknown;
    };
    if (isAllowedFormat(body.format) || isAllowedBrowser(body.browser) || typeof body.useArchive === "boolean") {
      configure({
        format: isAllowedFormat(body.format) ? body.format : undefined,
        browser: isAllowedBrowser(body.browser) ? body.browser : undefined,
        useArchive: typeof body.useArchive === "boolean" ? body.useArchive : undefined,
      });
    }
    if (typeof body.urls === "string") {
      const urls = parseYouTubeUrls(body.urls);
      const browser = isAllowedBrowser(body.browser) ? body.browser : "none";
      const result = await addUrls(urls, browser);
      return Response.json(result.snapshot);
    }
    return Response.json(snapshot());
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not update the queue.";
    return Response.json({ error: message }, { status: 400 });
  }
}
