import { accessSync, constants, existsSync, readdirSync, statSync } from "node:fs";
import { delimiter, join } from "node:path";
import { homedir } from "node:os";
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

export function managedBinDir(): string {
  const override = (process.env.HRVATKO_BIN_DIR ?? "").trim();
  if (override) return override;
  if (process.platform === "win32") {
    const local = process.env.LOCALAPPDATA || join(homedir(), "AppData", "Local");
    return join(local, "HrvatkoDownloader", "bin");
  }
  if (process.platform === "darwin") {
    return join(homedir(), "Library", "Application Support", "HrvatkoDownloader", "bin");
  }
  const xdg = (process.env.XDG_DATA_HOME ?? "").trim();
  return join(xdg || join(homedir(), ".local", "share"), "HrvatkoDownloader", "bin");
}

function wingetSearchDirs(): string[] {
  if (process.platform !== "win32") return [];
  const local = process.env.LOCALAPPDATA ?? "";
  const programFiles = process.env.ProgramFiles || "C:\\Program Files";
  const programFilesX86 = process.env["ProgramFiles(x86)"] || "C:\\Program Files (x86)";
  const dirs: string[] = [];
  if (local) {
    dirs.push(
      join(local, "Microsoft", "WinGet", "Links"),
      join(local, "Microsoft", "WinGet", "Packages"),
      join(local, "Microsoft", "WindowsApps"),
    );
  }
  dirs.push(
    join(programFiles, "WinGet", "Links"),
    join(programFiles, "WinGet", "Packages"),
    join(programFilesX86, "WinGet", "Links"),
    join(programFilesX86, "WinGet", "Packages"),
  );
  return dirs;
}

function findInDir(folder: string, names: string[], recursive: boolean): string | null {
  if (!folder || !existsSync(folder)) return null;
  for (const name of names) {
    const candidate = join(folder, name);
    if (isFile(candidate)) return candidate;
  }
  if (!recursive) return null;
  const stack = [folder];
  while (stack.length) {
    const current = stack.pop() as string;
    let entries: string[] = [];
    try {
      entries = readdirSync(current);
    } catch {
      continue;
    }
    for (const entry of entries) {
      const full = join(current, entry);
      try {
        const stats = statSync(full);
        if (stats.isDirectory()) stack.push(full);
        else if (names.includes(entry) && stats.isFile()) return full;
      } catch {
        continue;
      }
    }
  }
  return null;
}

function findManagedOrWinget(names: string[]): string | null {
  const managed = findInDir(managedBinDir(), names, false);
  if (managed) return managed;
  for (const folder of wingetSearchDirs()) {
    const recursive = folder.toLowerCase().includes("packages");
    const found = findInDir(folder, names, recursive);
    if (found) return found;
  }
  return null;
}

export function resolveYtdlp(): string | null {
  return (
    firstExisting([process.env.YTDLP_PATH ?? ""]) ||
    findOnPath(["yt-dlp", "yt-dlp.exe"]) ||
    findManagedOrWinget(["yt-dlp", "yt-dlp.exe"]) ||
    firstExisting([
      join(process.cwd(), "..", ".venv", "bin", "yt-dlp"),
      join(process.cwd(), ".venv", "bin", "yt-dlp"),
    ])
  );
}

export function resolveFfmpeg(): string | null {
  return (
    firstExisting([process.env.FFMPEG_PATH ?? ""]) ||
    findOnPath(["ffmpeg", "ffmpeg.exe"]) ||
    findManagedOrWinget(["ffmpeg", "ffmpeg.exe"])
  );
}

export function resolveJsRuntime(): { name: string; path: string } | null {
  const candidates: Array<[string, string[]]> = [
    ["deno", ["deno", "deno.exe"]],
    ["node", ["node", "node.exe"]],
    ["bun", ["bun", "bun.exe"]],
  ];
  for (const [name, bins] of candidates) {
    const onPath = findOnPath(bins);
    if (onPath) return { name, path: onPath };
    const managed = findInDir(managedBinDir(), bins, false);
    if (managed) return { name, path: managed };
  }
  return null;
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
