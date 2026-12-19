import { accessSync, constants } from "node:fs";
import { delimiter, join } from "node:path";
import { spawnSync } from "node:child_process";

export type BinaryStatus = {
  ytdlp: string | null;
  ffmpeg: string | null;
  ytdlpVersion: string;
  ffmpegVersion: string;
  ok: boolean;
  message: string;
};

function isFile(path: string): boolean {
  try {
    accessSync(path, constants.X_OK);
    return true;
  } catch {
    try {
      accessSync(path, constants.F_OK);
      return true;
    } catch {
      return false;
    }
  }
}

function findOnPath(names: string[]): string | null {
  const pathValue = process.env.PATH ?? "";
  for (const folder of pathValue.split(delimiter)) {
    if (!folder) continue;
    for (const name of names) {
      const candidate = join(folder, name);
      if (isFile(candidate)) return candidate;
    }
  }
  return null;
}

function firstExisting(paths: string[]): string | null {
  for (const path of paths) {
    if (path && isFile(path)) return path;
  }
  return null;
}

export function resolveYtdlp(): string | null {
  return (
    firstExisting([process.env.YTDLP_PATH ?? ""]) ||
    findOnPath(["yt-dlp", "yt-dlp.exe"]) ||
    firstExisting([
      join(process.cwd(), "..", ".venv", "bin", "yt-dlp"),
      join(process.cwd(), ".venv", "bin", "yt-dlp"),
    ])
  );
}

export function resolveFfmpeg(): string | null {
  return (
    firstExisting([process.env.FFMPEG_PATH ?? ""]) ||
    findOnPath(["ffmpeg", "ffmpeg.exe"])
  );
}

function probe(command: string, args: string[]): string {
  const result = spawnSync(command, args, {
    encoding: "utf8",
    timeout: 15000,
    windowsHide: true,
  });
  const text = `${result.stdout ?? ""}${result.stderr ?? ""}`.trim();
  return text.split(/\r?\n/)[0] ?? "";
}

const BINARY_CACHE_TTL_MS = 60_000;

type BinaryCache = { at: number; value: BinaryStatus };

const globalBinaries = globalThis as typeof globalThis & { __hrvatkoBinaryCache?: BinaryCache | null };

export function invalidateBinaryCache() {
  globalBinaries.__hrvatkoBinaryCache = null;
}

function probeBinaries(): BinaryStatus {
  const ytdlp = resolveYtdlp();
  const ffmpeg = resolveFfmpeg();
  const missing: string[] = [];
  if (!ytdlp) missing.push("yt-dlp");
  if (!ffmpeg) missing.push("ffmpeg");
  return {
    ytdlp,
    ffmpeg,
    ytdlpVersion: ytdlp ? probe(ytdlp, ["--version"]) : "",
    ffmpegVersion: ffmpeg ? probe(ffmpeg, ["-version"]) : "",
    ok: Boolean(ytdlp && ffmpeg),
    message: missing.length
      ? `${missing.join(" and ")} ${missing.length === 1 ? "is" : "are"} not available on this server.`
      : "",
  };
}

export function checkBinaries(): BinaryStatus {
  const cached = globalBinaries.__hrvatkoBinaryCache;
  if (cached && Date.now() - cached.at < BINARY_CACHE_TTL_MS) return cached.value;
  const value = probeBinaries();
  globalBinaries.__hrvatkoBinaryCache = { at: Date.now(), value };
  return value;
}
