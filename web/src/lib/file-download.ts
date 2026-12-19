import { createReadStream, statSync } from "node:fs";
import { Readable } from "node:stream";

export type ByteRange = { start: number; end: number };

export function parseByteRange(header: string | null, size: number): ByteRange | "unsatisfiable" | null {
  if (!header) return null;
  const match = /^bytes=(\d*)-(\d*)$/i.exec(header.trim());
  if (!match) return null;
  const startText = match[1];
  const endText = match[2];
  if (!startText && !endText) return "unsatisfiable";
  if (!startText) {
    const suffix = Number(endText);
    if (!Number.isFinite(suffix) || suffix <= 0) return "unsatisfiable";
    if (size <= 0) return "unsatisfiable";
    const start = Math.max(0, size - suffix);
    return { start, end: size - 1 };
  }
  const start = Number(startText);
  const end = endText ? Number(endText) : size - 1;
  if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end < start || start >= size) {
    return "unsatisfiable";
  }
  return { start, end: Math.min(end, size - 1) };
}

export function contentDisposition(fileName: string): string {
  const ascii = fileName.replace(/[^\x20-\x7E]/g, "_").replace(/"/g, "");
  return `attachment; filename="${ascii}"; filename*=UTF-8''${encodeURIComponent(fileName)}`;
}

function destroyOnAbort(request: Request, stream: ReturnType<typeof createReadStream>) {
  const abort = () => {
    stream.destroy();
  };
  if (request.signal.aborted) {
    abort();
    return;
  }
  request.signal.addEventListener("abort", abort, { once: true });
  stream.once("close", () => request.signal.removeEventListener("abort", abort));
}

export function streamFileResponse(options: {
  path: string;
  fileName: string;
  request: Request;
  extraHeaders?: HeadersInit;
  contentType?: string;
}): Response {
  const stats = statSync(options.path);
  const size = stats.size;
  const range = parseByteRange(options.request.headers.get("range"), size);
  const headers = new Headers(options.extraHeaders);
  headers.set("Content-Type", options.contentType || "application/octet-stream");
  headers.set("Content-Disposition", contentDisposition(options.fileName));
  headers.set("Cache-Control", "no-store");
  headers.set("Accept-Ranges", "bytes");

  if (range === "unsatisfiable") {
    headers.set("Content-Range", `bytes */${size}`);
    headers.set("Content-Length", "0");
    return new Response(null, { status: 416, headers });
  }

  const start = range ? range.start : 0;
  const end = range ? range.end : Math.max(0, size - 1);
  const length = size === 0 ? 0 : end - start + 1;
  headers.set("Content-Length", String(length));
  if (range) {
    headers.set("Content-Range", `bytes ${start}-${end}/${size}`);
  }

  if (size === 0) {
    return new Response(null, { status: range ? 206 : 200, headers });
  }

  const nodeStream = createReadStream(options.path, { start, end });
  destroyOnAbort(options.request, nodeStream);
  const body = Readable.toWeb(nodeStream) as ReadableStream<Uint8Array>;
  return new Response(body, { status: range ? 206 : 200, headers });
}
