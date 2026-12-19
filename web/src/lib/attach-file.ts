import { existsSync, readdirSync, statSync } from "node:fs";
import { basename, extname, join, resolve } from "node:path";

export const MEDIA_EXTENSIONS = [".mp3", ".mp4", ".m4a", ".webm", ".opus", ".mkv", ".flac", ".ogg", ".wav", ".aac", ".mov", ".m4v"];

const MEDIA_EXT_SET = new Set(MEDIA_EXTENSIONS);

export type MediaSnapshot = {
  files: Set<string>;
  startedAtMs: number;
};

export type AttachedFile = {
  filePath: string;
  fileName: string;
  sizeBytes: number;
};

function walkMedia(root: string, found: Set<string>) {
  if (!root || !existsSync(/* turbopackIgnore: true */ root)) return;
  let names: string[] = [];
  try {
    names = readdirSync(/* turbopackIgnore: true */ root);
  } catch {
    return;
  }
  for (const name of names) {
    const path = join(root, name);
    let stats;
    try {
      stats = statSync(/* turbopackIgnore: true */ path);
    } catch {
      continue;
    }
    if (stats.isDirectory()) {
      walkMedia(path, found);
      continue;
    }
    if (MEDIA_EXT_SET.has(extname(name).toLowerCase())) {
      found.add(resolve(path));
    }
  }
}

export function listMediaFiles(root: string): Set<string> {
  const found = new Set<string>();
  walkMedia(root, found);
  return found;
}

export function snapshotMedia(root: string, startedAtMs = Date.now()): MediaSnapshot {
  return { files: listMediaFiles(root), startedAtMs };
}

function assignedSet(assigned: Iterable<string>): Set<string> {
  const paths = new Set<string>();
  for (const item of assigned) {
    if (!item) continue;
    try {
      paths.add(resolve(item));
    } catch {
      paths.add(item);
    }
  }
  return paths;
}

function existingCandidate(candidate: string): string | null {
  if (!candidate) return null;
  if (!existsSync(/* turbopackIgnore: true */ candidate)) return null;
  try {
    return resolve(candidate);
  } catch {
    return candidate;
  }
}

export function findDownloadedFile(options: {
  outputDir: string;
  hinted: string;
  expectedExt: string;
  assigned?: Iterable<string>;
  snapshot?: MediaSnapshot;
}): string | null {
  const ext = options.expectedExt.startsWith(".") ? options.expectedExt.toLowerCase() : `.${options.expectedExt.toLowerCase()}`;
  const hinted = (options.hinted || "").trim();
  const candidates = [hinted, hinted ? hinted.replace(/\.[^.]+$/, ext) : ""];
  for (const candidate of candidates) {
    const resolved = existingCandidate(candidate);
    if (resolved) return resolved;
  }

  const assigned = assignedSet(options.assigned || []);
  const current = listMediaFiles(options.outputDir);
  const expected = ext;
  const ranked: Array<{ path: string; mtime: number; preferred: number }> = [];
  for (const path of current) {
    if (assigned.has(path)) continue;
    let stats;
    try {
      stats = statSync(/* turbopackIgnore: true */ path);
    } catch {
      continue;
    }
    const isNew = options.snapshot ? !options.snapshot.files.has(path) : true;
    const modifiedAfterStart = options.snapshot ? stats.mtimeMs + 1500 >= options.snapshot.startedAtMs : true;
    if (!isNew && !modifiedAfterStart) continue;
    if (options.snapshot && !isNew && stats.mtimeMs < options.snapshot.startedAtMs) continue;
    const suffix = extname(path).toLowerCase();
    if (!MEDIA_EXT_SET.has(suffix)) continue;
    ranked.push({
      path,
      mtime: stats.mtimeMs,
      preferred: suffix === expected ? 2 : isNew ? 1 : 0,
    });
  }
  ranked.sort((left, right) => right.preferred - left.preferred || right.mtime - left.mtime);
  return ranked[0]?.path ?? null;
}

export function attachDownloadedFile(options: {
  outputDir: string;
  hinted: string;
  expectedExt: string;
  assigned?: Iterable<string>;
  snapshot?: MediaSnapshot;
}): AttachedFile | null {
  const filePath = findDownloadedFile(options);
  if (!filePath) return null;
  let sizeBytes = 0;
  try {
    sizeBytes = statSync(/* turbopackIgnore: true */ filePath).size;
  } catch {
    sizeBytes = 0;
  }
  return {
    filePath,
    fileName: basename(filePath),
    sizeBytes,
  };
}
