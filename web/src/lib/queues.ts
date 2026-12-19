export type TabTrack = { status: string };

const REMAINING = new Set(["Queued", "Downloading", "Retrying (fallback)", "Converting"]);

export function tabCounts(tracks: TabTrack[]): { remaining: number; total: number; failed: number } {
  return {
    remaining: tracks.filter((track) => REMAINING.has(track.status)).length,
    total: tracks.length,
    failed: tracks.filter((track) => track.status === "Failed").length,
  };
}

export const MODE_SINGLES = {
  music: "singles",
  video: "video-singles",
  anywhere: "anywhere-singles",
} as const;

export function tabTitle(kind: "singles" | "playlist", name: string, tracks: TabTrack[], singlesLabel: string): string {
  const label = kind === "singles" ? singlesLabel : name || "Playlist";
  const counts = tabCounts(tracks);
  return `${label} ${counts.remaining}/${counts.total} (${counts.failed})`;
}

export function tabNeedsCloseConfirm(tracks: TabTrack[]): boolean {
  return tracks.some((track) => REMAINING.has(track.status));
}

export function tabVisualState(
  tracks: TabTrack[],
  running: boolean,
  stoppedByUser: boolean,
): "idle" | "ongoing" | "stopped" | "done" {
  if (running) return "ongoing";
  if (stoppedByUser) return "stopped";
  if (!tracks.length) return "idle";
  if (tracks.some((track) => track.status === "Failed")) return "stopped";
  if (tracks.every((track) => track.status === "Done")) return "done";
  return "idle";
}

export function looksLikePlaylist(url: string): boolean {
  return /list=|\/playlist|\/sets\//i.test(url);
}

export function routeKind(url: string, tracks: { playlistTitle: string }[]): "playlist" | "singles" {
  if (looksLikePlaylist(url) || tracks.some((track) => track.playlistTitle)) return "playlist";
  return "singles";
}

export function sanitizeFolderName(name: string): string {
  const cleaned = name.replace(/[<>:"/\\|?*]/g, "_").replace(/\s+/g, " ").trim().replace(/^\.+|\.+$/g, "");
  return cleaned.slice(0, 120) || "Playlist";
}
