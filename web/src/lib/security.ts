const ALLOWED_HOSTS = new Set([
  "youtube.com",
  "www.youtube.com",
  "m.youtube.com",
  "music.youtube.com",
  "youtu.be",
  "www.youtu.be",
]);

export function refuseCrossSiteWrite(request: Request): Response | null {
  const site = request.headers.get("sec-fetch-site");
  if (site && site !== "same-origin" && site !== "none") {
    return Response.json({ error: "Cross-site requests are not allowed." }, { status: 403 });
  }
  return null;
}

export function parseAnyUrls(text: string): string[] {
  const urls: string[] = [];
  const seen = new Set<string>();
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    const normalized = normalizeAnyUrl(line);
    if (normalized && !seen.has(normalized)) {
      seen.add(normalized);
      urls.push(normalized);
    }
  }
  return urls;
}

export function normalizeAnyUrl(value: string): string | null {
  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    return null;
  }
  if (parsed.protocol !== "https:" && parsed.protocol !== "http:") return null;
  if (parsed.username || parsed.password) return null;
  const host = parsed.hostname.toLowerCase();
  if (!host || host === "localhost" || host.endsWith(".localhost") || host === "127.0.0.1" || host === "::1") {
    return null;
  }
  parsed.hash = "";
  return parsed.toString();
}

export function parseYouTubeUrls(text: string): string[] {
  const urls: string[] = [];
  const seen = new Set<string>();
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    const normalized = normalizeYouTubeUrl(line);
    if (normalized && !seen.has(normalized)) {
      seen.add(normalized);
      urls.push(normalized);
    }
  }
  return urls;
}

export function normalizeYouTubeUrl(value: string): string | null {
  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    return null;
  }
  if (parsed.protocol !== "https:" && parsed.protocol !== "http:") return null;
  if (parsed.username || parsed.password) return null;
  const host = parsed.hostname.toLowerCase();
  if (!ALLOWED_HOSTS.has(host)) return null;
  parsed.protocol = "https:";
  parsed.hash = "";
  return parsed.toString();
}

export function isAllowedFormat(value: unknown): value is "mp3" | "original" | "flac" {
  return value === "mp3" || value === "original" || value === "flac";
}

export function isAllowedVideoQuality(
  value: unknown,
): value is "best" | "2160" | "1440" | "1080" | "720" | "480" | "360" {
  return value === "best" || value === "2160" || value === "1440" || value === "1080" || value === "720" || value === "480" || value === "360";
}

export function isAllowedMode(value: unknown): value is "music" | "video" | "anywhere" {
  return value === "music" || value === "video" || value === "anywhere";
}

export function isAllowedBrowser(value: unknown): value is "none" | "chrome" | "edge" | "firefox" {
  return value === "none" || value === "chrome" || value === "edge" || value === "firefox";
}
