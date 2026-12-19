import { existsSync, readdirSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

function normalizePath(p: string): string {
  const resolved = resolve(p);
  return process.platform === "win32" ? resolved.toLowerCase() : resolved;
}

export const DEFAULT_TTL_MS = 2 * 60 * 60 * 1000;
export const DEFAULT_MAX_DISK_BYTES = 20 * 1024 * 1024 * 1024;
export const CLEANUP_INTERVAL_MS = 10 * 60 * 1000;

export type CleanupFile = {
  path: string;
  size: number;
  mtimeMs: number;
  active: boolean;
};

export type CleanupResult = {
  removedFiles: string[];
  removedDirs: string[];
  bytesFreed: number;
  remainingBytes: number;
};

export function webDownloadRoot(): string {
  return join(tmpdir(), "hrvatko-web");
}

export function fileTtlMs(): number {
  const raw = Number(process.env.HRVATKO_FILE_TTL_MS);
  return Number.isFinite(raw) && raw > 0 ? raw : DEFAULT_TTL_MS;
}

export function maxDiskBytes(): number {
  const raw = Number(process.env.HRVATKO_MAX_DISK_BYTES);
  return Number.isFinite(raw) && raw > 0 ? raw : DEFAULT_MAX_DISK_BYTES;
}

function walkFiles(root: string, activePaths: Set<string>, files: CleanupFile[], dirs: string[]) {
  if (!existsSync(root)) return;
  let entries: string[] = [];
  try {
    entries = readdirSync(root);
  } catch {
    return;
  }
  for (const name of entries) {
    const path = join(root, name);
    let stats;
    try {
      stats = statSync(path);
    } catch {
      continue;
    }
    if (stats.isDirectory()) {
      dirs.push(path);
      walkFiles(path, activePaths, files, dirs);
      continue;
    }
    if (!stats.isFile()) continue;
    const part = name.endsWith(".part") || name.endsWith(".ytdl") || name.endsWith(".temp") || name.endsWith(".tmp");
    files.push({
      path,
      size: stats.size,
      mtimeMs: stats.mtimeMs,
      active: part || activePaths.has(normalizePath(path)),
    });
  }
}

function removeEmptyDirs(root: string, removedDirs: string[]) {
  if (!existsSync(root)) return;
  const dirs: string[] = [];
  const files: CleanupFile[] = [];
  walkFiles(root, new Set(), files, dirs);
  for (const dir of dirs.sort((a, b) => b.length - a.length)) {
    try {
      if (existsSync(dir) && readdirSync(dir).length === 0) {
        rmSync(dir, { recursive: true, force: true });
        removedDirs.push(dir);
      }
    } catch {
      // Ignore races while downloads recreate folders.
    }
  }
}

export function collectDownloadUsage(root = webDownloadRoot(), activePaths: Iterable<string> = []): {
  files: CleanupFile[];
  totalBytes: number;
} {
  const files: CleanupFile[] = [];
  const normalizedActive = new Set(Array.from(activePaths, normalizePath));
  walkFiles(root, normalizedActive, files, []);
  return { files, totalBytes: files.reduce((sum, file) => sum + file.size, 0) };
}

export function runCleanup(options?: {
  root?: string;
  now?: number;
  ttlMs?: number;
  maxBytes?: number;
  activePaths?: Iterable<string>;
}): CleanupResult {
  const root = options?.root || webDownloadRoot();
  const now = options?.now ?? Date.now();
  const ttlMs = options?.ttlMs ?? fileTtlMs();
  const maxBytes = options?.maxBytes ?? maxDiskBytes();
  const active = new Set(options?.activePaths ?? []);
  const removedFiles: string[] = [];
  const removedDirs: string[] = [];
  let bytesFreed = 0;

  const expire = collectDownloadUsage(root, active);
  for (const file of expire.files) {
    if (file.active) continue;
    if (now - file.mtimeMs < ttlMs) continue;
    try {
      rmSync(file.path, { force: true });
      removedFiles.push(file.path);
      bytesFreed += file.size;
    } catch {
      // Keep going if a file is locked.
    }
  }

  let usage = collectDownloadUsage(root, active);
  if (usage.totalBytes > maxBytes) {
    const candidates = usage.files
      .filter((file) => !file.active)
      .sort((a, b) => a.mtimeMs - b.mtimeMs);
    for (const file of candidates) {
      if (usage.totalBytes <= maxBytes) break;
      try {
        rmSync(file.path, { force: true });
        removedFiles.push(file.path);
        bytesFreed += file.size;
        usage = { ...usage, totalBytes: usage.totalBytes - file.size };
      } catch {
        // Skip files that cannot be deleted.
      }
    }
  }

  removeEmptyDirs(root, removedDirs);
  const remaining = collectDownloadUsage(root, active);
  return { removedFiles, removedDirs, bytesFreed, remainingBytes: remaining.totalBytes };
}

const globalCleanup = globalThis as typeof globalThis & {
  __hrvatkoCleanupTimer?: ReturnType<typeof setInterval>;
  __hrvatkoCleanupStarted?: boolean;
};

export function startCleanupLoop(getActivePaths?: () => Iterable<string>): void {
  if (globalCleanup.__hrvatkoCleanupStarted) return;
  globalCleanup.__hrvatkoCleanupStarted = true;
  const sweep = () => {
    try {
      runCleanup({ activePaths: getActivePaths ? getActivePaths() : [] });
    } catch {
      // Cleanup must never crash the server.
    }
  };
  sweep();
  const timer = setInterval(sweep, CLEANUP_INTERVAL_MS);
  timer.unref?.();
  globalCleanup.__hrvatkoCleanupTimer = timer;
}
