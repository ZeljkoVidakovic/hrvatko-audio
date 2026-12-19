import { spawn } from "node:child_process";
import { mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { resolveJsRuntime } from "@/lib/binaries";
import { downloadSpawnOptions, killProcessTree } from "@/lib/proc";

export type AudioFormat = "mp3" | "original" | "flac";
export type VideoQuality = "best" | "2160" | "1440" | "1080" | "720" | "480" | "360";
export type DownloadMode = "music" | "video" | "anywhere";
export type CookieBrowser = "none" | "chrome" | "edge" | "firefox";
export type MediaKind = "audio" | "video";

export type Track = {
  id: string;
  title: string;
  url: string;
  playlistTitle: string;
  playlistIndex: number | null;
  quality: string;
  progress: number;
  speed: string;
  eta: string;
  status: "Queued" | "Downloading" | "Retrying (fallback)" | "Converting" | "Done" | "Failed";
  error: string;
  failLabel: string;
  fileName: string;
  filePath: string;
  tabId: string;
  mediaKind: MediaKind;
  videoQuality: VideoQuality;
  duration: string;
  durationSec: number;
  fileSize: number;
  fileSizeExact: boolean;
  resolution: string;
  source: string;
  forceDownload?: boolean;
  archiveSkipped?: boolean;
};

export const FORMAT_LABELS: Record<AudioFormat, string> = {
  mp3: "MP3 320 / best VBR",
  original: "Original best audio",
  flac: "FLAC",
};

export const VIDEO_QUALITIES: VideoQuality[] = ["best", "2160", "1440", "1080", "720", "480", "360"];

export const VIDEO_QUALITY_LABELS: Record<VideoQuality, string> = {
  best: "Best available (MP4)",
  "2160": "2160p (4K)",
  "1440": "1440p",
  "1080": "1080p",
  "720": "720p",
  "480": "480p",
  "360": "360p",
};

export function videoFormatSelector(quality: VideoQuality, attempt = 0): string {
  const height = quality === "best" ? null : Number(quality);
  const cap = height ? `[height<=${height}]` : "";
  if (attempt <= 0) {
    return `bestvideo${cap}[ext=mp4]+bestaudio[ext=m4a]/bestvideo${cap}+bestaudio/best${cap}[ext=mp4]/best${cap}/best`;
  }
  if (attempt === 1) {
    return `bestvideo${cap}+bestaudio/best${cap}/best`;
  }
  return `best${cap}/best`;
}

export function qualityLabel(mediaKind: MediaKind, formatKey: string): string {
  if (mediaKind === "video") {
    return VIDEO_QUALITY_LABELS[(formatKey as VideoQuality) || "best"] || VIDEO_QUALITY_LABELS.best;
  }
  return FORMAT_LABELS[(formatKey as AudioFormat) || "mp3"] || "";
}

const FALLBACKS = [
  { format: "bestaudio/best", extractorArgs: null },
  {
    format: "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best",
    extractorArgs: "youtube:player_client=default,web,android",
  },
  {
    format: "bestaudio[ext=m4a]/bestaudio/best",
    extractorArgs: "youtube:player_client=android,web",
  },
] as const;

export function sanitizeFolderName(name: string): string {
  const cleaned = name.replace(/[<>:"/\\|?*]/g, "_").replace(/\s+/g, " ").trim().replace(/^\.+|\.+$/g, "");
  return cleaned.slice(0, 120) || "Playlist";
}

export function outputTemplate(track: Track): string {
  if (track.playlistTitle) {
    const folder = sanitizeFolderName(track.playlistTitle);
    const index = track.playlistIndex ?? 0;
    return `${folder}/${String(index).padStart(3, "0")} - %(title)s.%(ext)s`;
  }
  return "%(title)s.%(ext)s";
}

function cookieArgs(browser: CookieBrowser, cookiesFile = ""): string[] {
  if (cookiesFile) return ["--cookies", cookiesFile];
  return browser === "none" ? [] : ["--cookies-from-browser", browser];
}

function jsRuntimeArgs(): string[] {
  const runtime = resolveJsRuntime();
  if (!runtime) return [];
  if (runtime.name === "deno") return ["--js-runtimes", "deno"];
  return ["--no-js-runtimes", "--js-runtimes", runtime.name];
}

export function expandArgs(
  url: string,
  browser: CookieBrowser,
  extractorArgs?: string,
  cookiesFile = "",
): string[] {
  const args = [
    "--flat-playlist",
    "--dump-json",
    "--skip-download",
    "--no-warnings",
    "--ignore-errors",
    "--yes-playlist",
    ...jsRuntimeArgs(),
    ...cookieArgs(browser, cookiesFile),
  ];
  if (extractorArgs) args.push("--extractor-args", extractorArgs);
  args.push(url);
  return args;
}

export function downloadArgs(options: {
  track: Track;
  outputDir: string;
  ffmpeg: string;
  format: AudioFormat;
  browser: CookieBrowser;
  cookiesFile?: string;
  useArchive: boolean;
  attempt: number;
  embedThumbnail: boolean;
  mediaKind?: MediaKind;
  videoQuality?: VideoQuality;
}): string[] {
  const video = (options.mediaKind || options.track.mediaKind) === "video";
  const spec = FALLBACKS[Math.min(options.attempt, FALLBACKS.length - 1)];
  const formatSelector = video
    ? videoFormatSelector(options.videoQuality || options.track.videoQuality || "best", options.attempt)
    : spec.format;
  const extractorArgs = video
    ? options.attempt <= 0
      ? null
      : options.attempt === 1
        ? "youtube:player_client=default,web,android"
        : "youtube:player_client=android,web"
    : spec.extractorArgs;
  const args = [
    "--newline",
    "--no-colors",
    "--progress",
    "--no-mtime",
    "--windows-filenames",
    "--no-playlist",
    "--retries",
    "3",
    "--fragment-retries",
    "3",
    "--socket-timeout",
    "30",
    "--encoding",
    "utf-8",
    ...jsRuntimeArgs(),
    "-f",
    formatSelector,
    "-o",
    outputTemplate(options.track),
    "-P",
    options.outputDir,
    "--ffmpeg-location",
    dirname(options.ffmpeg),
    "--embed-metadata",
    "--print",
    "after_move:HRVATKO_FILE:%(filepath)s",
    "--no-simulate",
    ...cookieArgs(options.browser, options.cookiesFile || ""),
  ];
  if (video) {
    args.push("--merge-output-format", "mp4");
  }
  if (options.embedThumbnail) {
    args.push("--embed-thumbnail", "--convert-thumbnails", "jpg");
  }
  if (extractorArgs) {
    args.push("--extractor-args", extractorArgs);
  }
  if (options.useArchive) {
    args.push("--download-archive", join(options.outputDir, "downloaded.txt"));
  }
  if (!video) {
    if (options.format === "mp3") {
      args.push("-x", "--audio-format", "mp3", "--audio-quality", "0");
    } else if (options.format === "flac") {
      args.push("-x", "--audio-format", "flac", "--audio-quality", "0");
    }
  }
  args.push(options.track.url);
  return args;
}

export function tracksFromDump(stdout: string, sourceUrl: string): Track[] {
  const entries: Record<string, unknown>[] = [];
  for (const line of stdout.split(/\r?\n/)) {
    const text = line.trim();
    if (!text.startsWith("{")) continue;
    try {
      const payload = JSON.parse(text) as Record<string, unknown>;
      entries.push(payload);
    } catch {
      // Ignore non-JSON log lines mixed into stdout.
    }
  }
  if (!entries.length) return [];

  let playlistTitle = "";
  let playlistCount = 0;
  for (const entry of entries) {
    playlistTitle = String(entry.playlist_title || entry.playlist || playlistTitle || "");
    if (typeof entry.playlist_count === "number") playlistCount = entry.playlist_count;
  }
  const looksLikePlaylist =
    entries.length > 1 ||
    playlistCount > 1 ||
    /list=|\/playlist|\/sets\//i.test(sourceUrl);

  return entries.map((entry, index) => {
    const videoId = String(entry.id ?? "");
    const rawUrl = String(entry.webpage_url || entry.url || "");
    const url =
      rawUrl.startsWith("http")
        ? rawUrl
        : videoId
          ? `https://www.youtube.com/watch?v=${videoId}`
          : sourceUrl;
    const playlistIndex = Number(entry.playlist_index || entry.playlist_autonumber || index + 1);
    const durationSec = Number(entry.duration || 0) || 0;
    const fileSize = Number(entry.filesize || entry.filesize_approx || 0) || 0;
    const hours = Math.floor(durationSec / 3600);
    const minutes = Math.floor((durationSec % 3600) / 60);
    const seconds = Math.floor(durationSec % 60);
    const duration = durationSec
      ? hours
        ? `${hours}:${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`
        : `${minutes}:${String(seconds).padStart(2, "0")}`
      : "";
    return {
      id: crypto.randomUUID(),
      title: String(entry.title || entry.id || sourceUrl),
      url,
      playlistTitle: looksLikePlaylist ? playlistTitle || "Playlist" : "",
      playlistIndex: looksLikePlaylist ? playlistIndex : null,
      quality: "",
      progress: 0,
      speed: "",
      eta: "",
      status: "Queued",
      error: "",
      failLabel: "",
      fileName: "",
      filePath: "",
      tabId: "",
      mediaKind: "audio",
      videoQuality: "best",
      duration,
      durationSec,
      fileSize,
      fileSizeExact: false,
      resolution: "",
      source: "",
      forceDownload: false,
      archiveSkipped: false,
    };
  });
}

export function videoIdFromUrl(url: string): string {
  try {
    const parsed = new URL(url);
    if (parsed.hostname.replace(/^www\./, "") === "youtu.be") {
      return parsed.pathname.replace(/^\//, "").split("/")[0] || "";
    }
    return parsed.searchParams.get("v") || "";
  } catch {
    return "";
  }
}

export type ProgressUpdate = {
  percent?: number;
  speed?: string;
  eta?: string;
  quality?: string;
  converting?: boolean;
  alreadyDone?: boolean;
  finishedPath?: string;
  errorLine?: string;
};

const PROGRESS_RE =
  /\[download\]\s+(\d+(?:\.\d+)?)%(?:\s+of\s+~?\s*(\S+))?(?:\s+in\s+(\S+))?(?:\s+at\s+(Unknown B\/s|\S+))?(?:\s+ETA\s+(\S+))?/i;

export function parseProgressLine(line: string): ProgressUpdate {
  const text = line.trim();
  const update: ProgressUpdate = {};
  if (!text) return update;
  if (text.startsWith("HRVATKO_FILE:")) {
    update.finishedPath = text.slice("HRVATKO_FILE:".length).trim();
    return update;
  }
  if (/has already been downloaded|already been recorded in the archive/i.test(text)) {
    update.alreadyDone = true;
    update.percent = 100;
    return update;
  }
  const formatMatch = text.match(/Downloading(?:\s+\d+)?\s+format(?:\(s\))?:\s*(.+)$/i);
  if (formatMatch) update.quality = formatMatch[1].trim();
  if (text.startsWith("[ExtractAudio]") || text.startsWith("[ffmpeg]") || text.includes("Merger")) {
    update.converting = true;
  }
  const progress = text.match(PROGRESS_RE);
  if (progress?.[1]) {
    update.percent = Number(progress[1]);
    const speed = (progress[4] || "").trim();
    const eta = (progress[5] || "").trim();
    if (speed && speed.toLowerCase() !== "unknown") update.speed = speed;
    if (eta && eta.toLowerCase() !== "unknown") update.eta = eta;
  }
  if (text.startsWith("ERROR:")) update.errorLine = text;
  return update;
}

export function runCapture(command: string, args: string[], timeoutMs = 180000): Promise<{
  code: number;
  stdout: string;
  stderr: string;
}> {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, downloadSpawnOptions());
    let stdout = "";
    let stderr = "";
    const timer = setTimeout(() => {
      killProcessTree(child);
      reject(new Error("Timed out while reading the URL."));
    }, timeoutMs);
    child.stdout.on("data", (chunk) => {
      stdout += String(chunk);
    });
    child.stderr.on("data", (chunk) => {
      stderr += String(chunk);
    });
    child.on("error", (error) => {
      clearTimeout(timer);
      reject(error);
    });
    child.on("close", (code) => {
      clearTimeout(timer);
      resolve({ code: code ?? 1, stdout, stderr });
    });
  });
}

export function ensureDir(path: string) {
  mkdirSync(path, { recursive: true });
}

export function lastError(output: string): string {
  const lines = output
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  for (let i = lines.length - 1; i >= 0; i -= 1) {
    if (lines[i].startsWith("ERROR:")) return lines[i].slice(6).trim() || lines[i];
  }
  return lines.at(-1) ?? "";
}

export function looksLikeThumbnailFailure(output: string): boolean {
  const lowered = output.toLowerCase();
  return lowered.includes("thumbnail") && /(error|unable|failed)/.test(lowered);
}
