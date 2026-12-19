import { existsSync, mkdirSync, readFileSync, renameSync, unlinkSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { dataFile } from "./data-dir.ts";

export type AdminSettings = {
  maxDownloadsPerSession: number;
  updatedAt: string;
};

export type SessionRecord = {
  firstSeen: number;
  lastSeen: number;
  downloadedCount: number;
  visited: boolean;
};

export type AnalyticsState = {
  totalVisits: number;
  uniqueVisitors: number;
  totalDownloads: number;
  sessions: Record<string, SessionRecord>;
};

export type DownloadRecord = {
  id: string;
  timestamp: string;
  title: string;
  url: string;
  filename: string;
  mode: string;
  format: string;
  sizeBytes: number;
  sessionId: string;
  status: string;
};

const ACTIVE_MS = 5 * 60 * 1000;
export const HARD_DOWNLOAD_CAP = 200;
const DEFAULT_SETTINGS: AdminSettings = {
  maxDownloadsPerSession: 0,
  updatedAt: new Date(0).toISOString(),
};

export function effectiveDownloadLimit(adminLimit = loadAdminSettings().maxDownloadsPerSession): number {
  const limit = Number(adminLimit);
  if (Number.isFinite(limit) && limit > 0) return Math.min(HARD_DOWNLOAD_CAP, Math.floor(limit));
  return HARD_DOWNLOAD_CAP;
}

function emptyAnalytics(): AnalyticsState {
  return { totalVisits: 0, uniqueVisitors: 0, totalDownloads: 0, sessions: {} };
}

function ensureDirFor(path: string) {
  mkdirSync(dirname(path), { recursive: true });
}

export function atomicWrite(path: string, contents: string) {
  ensureDirFor(path);
  const tmp = `${path}.${process.pid}.${Date.now()}.tmp`;
  writeFileSync(tmp, contents, "utf8");
  try {
    renameSync(tmp, path);
  } catch {
    writeFileSync(path, contents, "utf8");
    try {
      unlinkSync(tmp);
    } catch {
      // Temporary file already replaced or removed.
    }
  }
}

function readJson<T>(path: string, fallback: T): T {
  if (!existsSync(path)) return fallback;
  try {
    return JSON.parse(readFileSync(path, "utf8")) as T;
  } catch {
    return fallback;
  }
}

export function settingsPath(): string {
  return dataFile("admin-settings.json");
}

export function analyticsPath(): string {
  return dataFile("analytics.json");
}

export function historyPath(): string {
  return dataFile("downloads.jsonl");
}

export function loadAdminSettings(): AdminSettings {
  const parsed = readJson<Partial<AdminSettings>>(settingsPath(), DEFAULT_SETTINGS);
  const max = Number(parsed.maxDownloadsPerSession);
  const floored = Number.isFinite(max) && max > 0 ? Math.floor(max) : 0;
  return {
    maxDownloadsPerSession: floored > HARD_DOWNLOAD_CAP ? HARD_DOWNLOAD_CAP : floored,
    updatedAt: typeof parsed.updatedAt === "string" && parsed.updatedAt ? parsed.updatedAt : DEFAULT_SETTINGS.updatedAt,
  };
}

export function saveAdminSettings(input: { maxDownloadsPerSession?: unknown }): AdminSettings {
  const raw = Number(input.maxDownloadsPerSession);
  if (!Number.isFinite(raw) || raw < 0 || raw > HARD_DOWNLOAD_CAP || Math.floor(raw) !== raw) {
    throw new Error("Download limit must be 0 (unlimited up to 200) or a whole number from 1 to 200.");
  }
  const next: AdminSettings = {
    maxDownloadsPerSession: Math.floor(raw),
    updatedAt: new Date().toISOString(),
  };
  atomicWrite(settingsPath(), `${JSON.stringify(next, null, 2)}\n`);
  return next;
}

const ANALYTICS_FLUSH_MS = 20_000;

type AnalyticsMemory = {
  state: AnalyticsState;
  dirty: boolean;
  lastFlush: number;
  timer: ReturnType<typeof setTimeout> | null;
};

const globalAnalytics = globalThis as typeof globalThis & { __hrvatkoAnalytics?: AnalyticsMemory };

function readAnalyticsFromDisk(): AnalyticsState {
  const parsed = readJson<Partial<AnalyticsState>>(analyticsPath(), emptyAnalytics());
  return {
    totalVisits: Number(parsed.totalVisits) || 0,
    uniqueVisitors: Number(parsed.uniqueVisitors) || 0,
    totalDownloads: Number(parsed.totalDownloads) || 0,
    sessions: parsed.sessions && typeof parsed.sessions === "object" ? parsed.sessions : {},
  };
}

function analyticsMemory(): AnalyticsMemory {
  if (!globalAnalytics.__hrvatkoAnalytics) {
    globalAnalytics.__hrvatkoAnalytics = {
      state: readAnalyticsFromDisk(),
      dirty: false,
      lastFlush: 0,
      timer: null,
    };
  }
  return globalAnalytics.__hrvatkoAnalytics;
}

export function loadAnalytics(): AnalyticsState {
  return analyticsMemory().state;
}

export function flushAnalytics(): void {
  const memory = analyticsMemory();
  if (memory.timer) {
    clearTimeout(memory.timer);
    memory.timer = null;
  }
  if (!memory.dirty) return;
  atomicWrite(analyticsPath(), `${JSON.stringify(memory.state)}\n`);
  memory.dirty = false;
  memory.lastFlush = Date.now();
}

function scheduleAnalyticsFlush(immediate = false) {
  const memory = analyticsMemory();
  memory.dirty = true;
  if (immediate || Date.now() - memory.lastFlush >= ANALYTICS_FLUSH_MS) {
    flushAnalytics();
    return;
  }
  if (memory.timer) return;
  const wait = Math.max(250, ANALYTICS_FLUSH_MS - (Date.now() - memory.lastFlush));
  memory.timer = setTimeout(() => {
    memory.timer = null;
    flushAnalytics();
  }, wait);
  memory.timer.unref?.();
}

function saveAnalytics(state: AnalyticsState, immediate = false) {
  const memory = analyticsMemory();
  memory.state = state;
  scheduleAnalyticsFlush(immediate);
}

function sessionRecord(state: AnalyticsState, sid: string, now: number): SessionRecord {
  const existing = state.sessions[sid];
  if (existing) return existing;
  const created = { firstSeen: now, lastSeen: now, downloadedCount: 0, visited: false };
  state.sessions[sid] = created;
  state.uniqueVisitors += 1;
  return created;
}

export function touchSession(sid: string, visit = false, now = Date.now()): SessionRecord {
  const state = loadAnalytics();
  const record = sessionRecord(state, sid, now);
  const firstVisit = visit && !record.visited;
  record.lastSeen = now;
  if (visit && !record.visited) {
    record.visited = true;
    state.totalVisits += 1;
  } else if (visit) {
    state.totalVisits += 1;
    record.visited = true;
  }
  saveAnalytics(state, firstVisit);
  return record;
}

export function sessionDownloadedCount(sid: string): number {
  return loadAnalytics().sessions[sid]?.downloadedCount || 0;
}

export function remainingDownloads(sid: string, activeCount = 0): number | null {
  const limit = effectiveDownloadLimit();
  return Math.max(0, limit - sessionDownloadedCount(sid) - Math.max(0, activeCount));
}

export function canStartDownload(sid: string, activeCount = 0): boolean {
  const remaining = remainingDownloads(sid, activeCount);
  return remaining === null || remaining > 0;
}

export function recordCompletedDownload(record: DownloadRecord): void {
  const state = loadAnalytics();
  const session = sessionRecord(state, record.sessionId, Date.now());
  session.downloadedCount += 1;
  session.lastSeen = Date.now();
  state.totalDownloads += 1;
  saveAnalytics(state, true);
  const path = historyPath();
  ensureDirFor(path);
  writeFileSync(path, `${JSON.stringify(record)}\n`, { encoding: "utf8", flag: "a" });
}

export function listDownloadHistory(): DownloadRecord[] {
  const path = historyPath();
  if (!existsSync(path)) return [];
  const rows: DownloadRecord[] = [];
  for (const line of readFileSync(path, "utf8").split(/\r?\n/)) {
    const text = line.trim();
    if (!text) continue;
    try {
      const parsed = JSON.parse(text) as DownloadRecord;
      if (parsed && typeof parsed.id === "string") rows.push(parsed);
    } catch {
      // Skip a damaged line rather than dropping the rest of the history.
    }
  }
  return rows.reverse();
}

export function adminStats(now = Date.now()) {
  flushAnalytics();
  const analytics = loadAnalytics();
  const activeUsers = Object.values(analytics.sessions).filter((session) => now - session.lastSeen <= ACTIVE_MS).length;
  return {
    activeUsers,
    totalVisits: analytics.totalVisits,
    uniqueVisitors: analytics.uniqueVisitors,
    totalDownloads: analytics.totalDownloads,
    updatedAt: new Date(now).toISOString(),
  };
}

export function csvEscape(value: unknown): string {
  const text = value == null ? "" : String(value);
  if (/[",\r\n]/.test(text)) return `"${text.replace(/"/g, '""')}"`;
  return text;
}

export function downloadsCsv(rows = listDownloadHistory()): string {
  const header = ["id", "timestamp", "title", "url", "filename", "mode", "format", "sizeBytes", "sessionId", "status"];
  const lines = [header.join(",")];
  for (const row of rows) {
    lines.push(
      [
        csvEscape(row.id),
        csvEscape(row.timestamp),
        csvEscape(row.title),
        csvEscape(row.url),
        csvEscape(row.filename),
        csvEscape(row.mode),
        csvEscape(row.format),
        csvEscape(row.sizeBytes),
        csvEscape(row.sessionId),
        csvEscape(row.status),
      ].join(","),
    );
  }
  return `\uFEFF${lines.join("\r\n")}\r\n`;
}

export function publicLimitState(sid: string, activeCount = 0) {
  const settings = loadAdminSettings();
  const used = sessionDownloadedCount(sid);
  const remaining = remainingDownloads(sid, activeCount);
  return {
    maxDownloadsPerSession: settings.maxDownloadsPerSession,
    effectiveLimit: effectiveDownloadLimit(settings.maxDownloadsPerSession),
    updatedAt: settings.updatedAt,
    sessionDownloadedCount: used,
    remainingDownloads: remaining,
  };
}
