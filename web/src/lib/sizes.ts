export const AUDIO_BITRATES_KBPS: Record<string, number> = {
  mp3: 320,
  original: 160,
  flac: 900,
};

export const VIDEO_BITRATES_KBPS: Record<string, number> = {
  best: 4500,
  "2160": 15000,
  "1440": 8000,
  "1080": 4500,
  "720": 2500,
  "480": 1000,
  "360": 600,
};

export const OVERHEAD_BYTES = 64 * 1024;

export function parseDurationSeconds(value: unknown): number {
  if (value == null || value === "") return 0;
  if (typeof value === "number") return Number.isFinite(value) ? Math.max(0, value) : 0;
  const text = String(value).trim();
  if (!text) return 0;
  if (/^\d+(?:\.\d+)?$/.test(text)) return Math.max(0, Number(text));
  const parts = text.split(":");
  const numbers = parts.map((part) => Number(part));
  if (numbers.some((part) => !Number.isFinite(part))) return 0;
  return Math.max(0, numbers.reduce((total, part) => total * 60 + part, 0));
}

export function bitrateKbps(mediaKind: string, formatKey: string): number {
  if (mediaKind === "video") return VIDEO_BITRATES_KBPS[formatKey || "best"] ?? VIDEO_BITRATES_KBPS.best;
  return AUDIO_BITRATES_KBPS[formatKey || "mp3"] ?? AUDIO_BITRATES_KBPS.mp3;
}

export function estimateBytes(durationSec: number, mediaKind: string, formatKey: string): number {
  if (durationSec <= 0) return 0;
  return Math.round(durationSec * bitrateKbps(mediaKind, formatKey) * 125) + OVERHEAD_BYTES;
}

export function formatSize(numBytes: number): string {
  let value = Math.max(0, numBytes);
  const units = ["B", "KB", "MB", "GB", "TB"];
  let unit = units[0];
  for (const next of units) {
    unit = next;
    if (value < 1024 || next === units[units.length - 1]) break;
    value /= 1024;
  }
  if (unit === "B") return `${Math.round(value)} B`;
  return `${value.toFixed(1)} ${unit}`;
}

export type SizeTrack = {
  duration?: string;
  durationSec?: number;
  fileSize?: number;
  fileSizeExact?: boolean;
  mediaKind?: string;
  videoQuality?: string;
  status?: string;
};

export function trackSizeBytes(track: SizeTrack, formatKey: string): { bytes: number; exact: boolean } {
  if (track.fileSizeExact && (track.fileSize || 0) > 0) {
    return { bytes: track.fileSize || 0, exact: true };
  }
  const duration = track.durationSec || parseDurationSeconds(track.duration);
  const kind = track.mediaKind || "audio";
  const key = kind === "video" ? track.videoQuality || formatKey || "best" : formatKey || "mp3";
  const estimated = estimateBytes(duration, kind, key);
  if (estimated > 0) return { bytes: estimated, exact: false };
  return { bytes: track.fileSize || 0, exact: false };
}

export function queueSize(tracks: SizeTrack[], formatKey: string): { bytes: number; exact: boolean } {
  if (!tracks.length) return { bytes: 0, exact: true };
  let bytes = 0;
  let exact = true;
  for (const track of tracks) {
    const size = trackSizeBytes(track, formatKey);
    bytes += size.bytes;
    if (!size.exact) exact = false;
  }
  return { bytes, exact };
}
