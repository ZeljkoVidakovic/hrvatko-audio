import { lookup } from "node:dns/promises";
import { isIP } from "node:net";
import { utf8ChildEnv } from "@/lib/proc";
import { expandArgs, runCapture, type CookieBrowser } from "@/lib/ytdlp";

export function discoverUtf8Env() {
  return utf8ChildEnv();
}

export type DiscoveredVideo = {
  title: string;
  url: string;
  duration: string;
  resolution: string;
  source: string;
  videoId: string;
  playlistTitle: string;
  playlistIndex: number | null;
};

const MEDIA_RE = /https?:\/\/[^\s"'<>\\]+?\.(?:mp4|webm|m3u8|mov|mkv|m4v|mpd)(?:\?[^\s"'<>\\]*)?/gi;
const MAX_HTML_BYTES = 2_000_000;

export function discoveryAction(videos: DiscoveredVideo[]): "none" | "single" | "picker" {
  if (!videos.length) return "none";
  if (videos.length === 1) return "single";
  return "picker";
}

export function isDirectMediaUrl(url: string): boolean {
  try {
    const path = new URL(url).pathname.toLowerCase();
    return [".mp4", ".webm", ".m3u8", ".mov", ".mkv", ".m4v", ".mpd"].some((ext) => path.endsWith(ext));
  } catch {
    return false;
  }
}

function ipv4Private(ip: string): boolean {
  const parts = ip.split(".").map((piece) => Number(piece));
  if (parts.length !== 4 || parts.some((part) => Number.isNaN(part))) return true;
  const [a, b] = parts;
  return (
    a === 10 ||
    a === 127 ||
    a === 0 ||
    (a === 169 && b === 254) ||
    (a === 172 && b >= 16 && b <= 31) ||
    (a === 192 && b === 168) ||
    a >= 224
  );
}

function ipBlocked(ip: string): boolean {
  if (ip.includes(":")) {
    const lowered = ip.toLowerCase();
    return lowered === "::1" || lowered.startsWith("fc") || lowered.startsWith("fd") || lowered.startsWith("fe80");
  }
  return ipv4Private(ip);
}

export async function isPublicHttpUrl(url: string): Promise<boolean> {
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return false;
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return false;
  if (parsed.username || parsed.password) return false;
  const host = parsed.hostname.toLowerCase();
  if (!host || host === "localhost" || host.endsWith(".localhost")) return false;
  if (isIP(host)) return !ipBlocked(host);
  try {
    const records = await lookup(host, { all: true });
    return records.length > 0 && records.every((record) => !ipBlocked(record.address));
  } catch {
    return false;
  }
}

function formatDuration(value: unknown): string {
  const total = Number(value);
  if (!Number.isFinite(total) || total <= 0) return "";
  const seconds = Math.floor(total);
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = seconds % 60;
  if (hours) return `${hours}:${String(minutes).padStart(2, "0")}:${String(rest).padStart(2, "0")}`;
  return `${minutes}:${String(rest).padStart(2, "0")}`;
}

function formatResolution(entry: Record<string, unknown>): string {
  if (typeof entry.height === "number" && entry.height > 0) return `${entry.height}p`;
  if (typeof entry.resolution === "string" && entry.resolution) return entry.resolution;
  return "";
}

function videoFromEntry(entry: Record<string, unknown>, sourceUrl: string, playlistTitle: string, index: number | null): DiscoveredVideo {
  const videoId = String(entry.id ?? "");
  const rawUrl = String(entry.webpage_url || entry.url || "");
  const url = rawUrl.startsWith("http") ? rawUrl : videoId ? `https://www.youtube.com/watch?v=${videoId}` : sourceUrl;
  const playlistIndex = Number(entry.playlist_index || entry.playlist_autonumber || index || 0) || index;
  return {
    title: String(entry.title || entry.id || sourceUrl),
    url,
    duration: formatDuration(entry.duration),
    resolution: formatResolution(entry),
    source: String(entry.extractor_key || entry.extractor || entry.ie_key || "yt-dlp"),
    videoId,
    playlistTitle: playlistTitle || String(entry.playlist_title || ""),
    playlistIndex,
  };
}

export function videosFromDump(stdout: string, sourceUrl: string): DiscoveredVideo[] {
  const trimmed = stdout.trim();
  if (trimmed.startsWith("{")) {
    try {
      const payload = JSON.parse(trimmed) as Record<string, unknown>;
      const entries = payload.entries;
      if (Array.isArray(entries) && entries.length) {
        return dedupe(
          entries
            .filter((entry): entry is Record<string, unknown> => Boolean(entry) && typeof entry === "object")
            .map((entry, index) => videoFromEntry(entry, sourceUrl, String(payload.title || payload.playlist_title || ""), index + 1)),
        );
      }
      if (payload.formats || payload.url || payload.webpage_url || payload.id) {
        const extractor = String(payload.extractor || payload.ie_key || "").toLowerCase();
        const video = videoFromEntry(payload, sourceUrl, "", null);
        if (extractor === "generic" && !payload.formats && !isDirectMediaUrl(video.url)) return [];
        return [video];
      }
    } catch {
      // Fall through to line-delimited JSON.
    }
  }
  const videos: DiscoveredVideo[] = [];
  for (const line of stdout.split(/\r?\n/)) {
    const text = line.trim();
    if (!text.startsWith("{")) continue;
    try {
      const entry = JSON.parse(text) as Record<string, unknown>;
      videos.push(videoFromEntry(entry, sourceUrl, String(entry.playlist_title || ""), null));
    } catch {
      // Ignore log lines.
    }
  }
  return dedupe(videos);
}

export function discoverFromHtml(html: string, baseUrl: string): DiscoveredVideo[] {
  const found: DiscoveredVideo[] = [];
  const add = (raw: string, source: string, title = "") => {
    try {
      const url = new URL(raw, baseUrl).toString();
      if (!url.startsWith("http://") && !url.startsWith("https://")) return;
      const name = title || url.split("/").pop() || url;
      found.push({
        title: name,
        url,
        duration: "",
        resolution: "",
        source,
        videoId: "",
        playlistTitle: "",
        playlistIndex: null,
      });
    } catch {
      // Ignore invalid URLs.
    }
  };

  for (const match of html.matchAll(/<video\b([^>]*)>([\s\S]*?)<\/video>/gi)) {
    const attrs = match[1] || "";
    const inner = match[2] || "";
    const src = attrs.match(/\bsrc=["']([^"']+)["']/i)?.[1];
    const title = attrs.match(/\btitle=["']([^"']+)["']/i)?.[1] || "";
    if (src) add(src, "video tag", title);
    for (const source of inner.matchAll(/<source\b[^>]*\bsrc=["']([^"']+)["'][^>]*>/gi)) {
      add(source[1], "source tag", title);
    }
  }
  for (const match of html.matchAll(/<iframe\b[^>]*\bsrc=["']([^"']+)["'][^>]*>/gi)) {
    add(match[1], "iframe");
  }
  for (const match of html.matchAll(/<meta\b[^>]*(?:property|name)=["'](og:video(?::url|:secure_url)?|twitter:player:stream)["'][^>]*content=["']([^"']+)["'][^>]*>/gi)) {
    add(match[2], match[1]);
  }
  for (const match of html.matchAll(/<meta\b[^>]*content=["']([^"']+)["'][^>]*(?:property|name)=["'](og:video(?::url|:secure_url)?|twitter:player:stream)["'][^>]*>/gi)) {
    add(match[1], match[2]);
  }
  for (const match of html.matchAll(MEDIA_RE)) {
    add(match[0], "media url");
  }
  return dedupe(found);
}

export async function fetchHtml(url: string): Promise<string> {
  if (!(await isPublicHttpUrl(url))) {
    throw new Error("That URL is not a public http(s) address.");
  }
  const response = await fetch(url, {
    redirect: "follow",
    headers: { "User-Agent": "HrvatkoMP3Downloader/0.3.4", Accept: "text/html,application/xhtml+xml" },
    signal: AbortSignal.timeout(15000),
  });
  const buffer = Buffer.from(await response.arrayBuffer());
  const slice = buffer.subarray(0, MAX_HTML_BYTES);
  return slice.toString("utf8");
}

export async function discoverUrl(
  url: string,
  ytdlp: string,
  browser: CookieBrowser,
  cookiesFile = "",
  depth = 0,
): Promise<{ videos: DiscoveredVideo[]; error: string }> {
  let lastError = "";
  for (const extractorArgs of [undefined, "youtube:player_client=default,web,android"]) {
    try {
      const utf8Env = discoverUtf8Env();
      if (utf8Env.PYTHONUTF8 !== "1" || utf8Env.PYTHONIOENCODING !== "utf-8") {
        throw new Error("yt-dlp discovery must run with UTF-8 stdio.");
      }
      const result = await runCapture(ytdlp, ["-J", ...expandArgs(url, browser, extractorArgs, cookiesFile).filter((arg) => arg !== "--dump-json")], 60000);
      const videos = videosFromDump(result.stdout, url);
      if (videos.length) return { videos, error: "" };
      lastError = result.stderr || result.stdout || lastError;
    } catch (error) {
      lastError = error instanceof Error ? error.message : String(error);
    }
  }
  try {
    const html = await fetchHtml(url);
    const found = discoverFromHtml(html, url);
    const resolved: DiscoveredVideo[] = [];
    for (const item of found) {
      if (isDirectMediaUrl(item.url)) {
        resolved.push(item);
        continue;
      }
      const nested = depth >= 1 ? { videos: [], error: "" } : await discoverUrl(item.url, ytdlp, browser, cookiesFile, depth + 1);
      if (nested.videos.length) resolved.push(...nested.videos);
      else resolved.push(item);
    }
    const unique = dedupe(resolved);
    if (unique.length) return { videos: unique, error: "" };
  } catch (error) {
    lastError = lastError || (error instanceof Error ? error.message : String(error));
  }
  return { videos: [], error: lastError || "No videos were found on this page." };
}

function dedupe(videos: DiscoveredVideo[]): DiscoveredVideo[] {
  const seen = new Set<string>();
  const unique: DiscoveredVideo[] = [];
  for (const video of videos) {
    if (!video.url || seen.has(video.url)) continue;
    seen.add(video.url);
    unique.push(video);
  }
  return unique;
}
