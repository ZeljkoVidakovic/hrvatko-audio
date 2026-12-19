import { spawn, type ChildProcess } from "node:child_process";
import { existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join, resolve, sep } from "node:path";
import { withBase } from "@/lib/base-path";
import { checkBinaries, invalidateBinaryCache } from "@/lib/binaries";
import { runCleanup, startCleanupLoop } from "@/lib/cleanup";
import { discoverUrl, isPublicHttpUrl, type DiscoveredVideo } from "@/lib/discover";
import { chromeCookieProblem, classifyError, shortStatus, shouldRetry } from "@/lib/errors";
import { attachDownloadedFile, snapshotMedia, type MediaSnapshot } from "@/lib/attach-file";
import { downloadSpawnOptions, utf8ChildEnv, killProcessTree, stallTimeoutMs } from "@/lib/proc";
import {
  canStartDownload,
  effectiveDownloadLimit,
  publicLimitState,
  recordCompletedDownload,
} from "@/lib/runtime-store";
import {
  looksLikePlaylist,
  MODE_SINGLES,
  routeKind,
  sanitizeFolderName,
  tabNeedsCloseConfirm,
  tabVisualState,
} from "@/lib/queues";
import {
  downloadArgs,
  ensureDir,
  expandArgs,
  FORMAT_LABELS,
  lastError,
  looksLikeThumbnailFailure,
  parseProgressLine,
  qualityLabel,
  runCapture,
  tracksFromDump,
  videoIdFromUrl,
  type AudioFormat,
  type CookieBrowser,
  type DownloadMode,
  type Track,
  type VideoQuality,
} from "@/lib/ytdlp";
import { estimateBytes, parseDurationSeconds } from "@/lib/sizes";

type TabState = {
  id: string;
  kind: "singles" | "playlist";
  name: string;
  mode: DownloadMode;
  tracks: Track[];
  running: boolean;
  paused: boolean;
  stopping: boolean;
  stoppedByUser: boolean;
};

type SessionState = {
  sid: string;
  tabs: TabState[];
  logs: string[];
  format: AudioFormat;
  videoQuality: VideoQuality;
  browser: CookieBrowser;
  useArchive: boolean;
  delaySeconds: number;
  concurrency: number;
  outputDir: string;
  cookiesFile: string;
  active: Map<string, ChildProcess>;
  cancelled: Set<string>;
  lastSeen: number;
};

const MAX_URLS = 20;
const MAX_LOGS = 500;
const QUEUE_LOG_LIMIT = 200;

function queueLimit(): number {
  return effectiveDownloadLimit();
}

function assertQueueRoom(session: SessionState) {
  const limit = queueLimit();
  if (allTracks(session).length >= limit) {
    throw new Error(`The queue can hold at most ${limit} tracks.`);
  }
}

function emptyTrack(partial: Partial<Track> & Pick<Track, "id" | "title" | "url">): Track {
  return {
    playlistTitle: "",
    playlistIndex: null,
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
    duration: "",
    durationSec: 0,
    fileSize: 0,
    fileSizeExact: false,
    resolution: "",
    source: "",
    forceDownload: false,
    archiveSkipped: false,
    ...partial,
  };
}

function estimateTrack(track: Track, format: AudioFormat, videoQuality: VideoQuality) {
  if (track.fileSizeExact && track.fileSize > 0) return;
  const duration = track.durationSec || parseDurationSeconds(track.duration);
  track.durationSec = duration;
  const key = track.mediaKind === "video" ? track.videoQuality || videoQuality : format;
  const estimated = estimateBytes(duration, track.mediaKind, key);
  if (estimated) {
    track.fileSize = estimated;
    track.fileSizeExact = false;
    return;
  }
  if (track.fileSize > 0) track.fileSizeExact = false;
}

function singlesTab(mode: DownloadMode): TabState {
  return {
    id: MODE_SINGLES[mode],
    kind: "singles",
    name: "Singles",
    mode,
    tracks: [],
    running: false,
    paused: false,
    stopping: false,
    stoppedByUser: false,
  };
}

const globalStore = globalThis as typeof globalThis & { __hrvatkoSessions?: Map<string, SessionState> };

function sessions(): Map<string, SessionState> {
  if (!globalStore.__hrvatkoSessions) globalStore.__hrvatkoSessions = new Map();
  return globalStore.__hrvatkoSessions;
}

function createSession(sid: string): SessionState {
  const outputDir = join(tmpdir(), "hrvatko-web", sid);
  ensureDir(outputDir);
  return {
    sid,
    tabs: [singlesTab("music"), singlesTab("video"), singlesTab("anywhere")],
    logs: [],
    format: "mp3",
    videoQuality: "best",
    browser: "none",
    useArchive: false,
    delaySeconds: 2.5,
    concurrency: 2,
    outputDir,
    cookiesFile: "",
    active: new Map(),
    cancelled: new Set(),
    lastSeen: Date.now(),
  };
}

function touch(session: SessionState) {
  session.lastSeen = Date.now();
}

export function activeDownloadPaths(): string[] {
  const paths: string[] = [];
  for (const session of sessions().values()) {
    if (!session.active.size) continue;
    for (const track of allTracks(session)) {
      if (session.active.has(track.id) && track.filePath) paths.push(track.filePath);
    }
    try {
      const walk = (dir: string) => {
        for (const name of readdirSync(dir)) {
          const path = join(dir, name);
          const stats = statSync(path);
          if (stats.isDirectory()) walk(path);
          else if (Date.now() - stats.mtimeMs < 15 * 60 * 1000) paths.push(path);
        }
      };
      if (existsSync(session.outputDir)) walk(session.outputDir);
    } catch {
      // Ignore folders that disappeared during cleanup.
    }
  }
  return paths;
}

function maybeCleanup() {
  try {
    startCleanupLoop(() => activeDownloadPaths());
    runCleanup({ activePaths: activeDownloadPaths() });
  } catch {
    // Cleanup should never break queue operations.
  }
}

function state(sid: string): SessionState {
  const store = sessions();
  const existing = store.get(sid);
  if (existing) {
    touch(existing);
    if (!existing.cancelled) existing.cancelled = new Set();
    if (!existing.active) existing.active = new Map();
    if (!existing.videoQuality) existing.videoQuality = "best";
    for (const mode of ["music", "video", "anywhere"] as const) {
      if (!existing.tabs.some((tab) => tab.id === MODE_SINGLES[mode])) existing.tabs.push(singlesTab(mode));
    }
    for (const tab of existing.tabs) {
      if (!tab.mode) tab.mode = tab.id === "video-singles" ? "video" : tab.id === "anywhere-singles" ? "anywhere" : "music";
    }
    return existing;
  }
  const created = createSession(sid);
  store.set(sid, created);
  maybeCleanup();
  return created;
}

function log(session: SessionState, line: string) {
  session.logs.push(line);
  if (session.logs.length > MAX_LOGS) session.logs.splice(0, session.logs.length - MAX_LOGS);
}

function allTracks(session: SessionState): Track[] {
  return session.tabs.flatMap((tab) => tab.tracks);
}

function findTab(session: SessionState, tabId: string): TabState | undefined {
  return session.tabs.find((tab) => tab.id === tabId);
}

function findTrack(session: SessionState, trackId: string): { tab: TabState; track: Track } | null {
  for (const tab of session.tabs) {
    const track = tab.tracks.find((item) => item.id === trackId);
    if (track) return { tab, track };
  }
  return null;
}

function signedIn(session: SessionState): boolean {
  return Boolean(session.cookiesFile && existsSync(session.cookiesFile));
}

function cookieBrowser(session: SessionState): CookieBrowser {
  return session.cookiesFile ? "none" : session.browser;
}

export function snapshot(sid: string) {
  const session = state(sid);
  const binaries = checkBinaries();
  const tracks = allTracks(session);
  const done = tracks.filter((track) => track.status === "Done").length;
  const failed = tracks.filter((track) => track.status === "Failed").length;
  const active = tracks.filter((track) =>
    ["Downloading", "Retrying (fallback)", "Converting"].includes(track.status),
  ).length;
  const progress =
    tracks.length === 0
      ? 0
      : Math.round(tracks.reduce((sum, track) => sum + (track.status === "Done" ? 100 : track.progress), 0) / tracks.length);
  return {
    binaries,
    signedIn: signedIn(session),
    tabs: session.tabs.map((tab) => ({
      id: tab.id,
      kind: tab.kind,
      name: tab.name,
      mode: tab.mode,
      running: tab.running,
      paused: tab.paused,
      state: tabVisualState(tab.tracks, tab.running, tab.stoppedByUser && !tab.running),
      tracks: tab.tracks.map((track) => ({
        ...track,
        filePath: undefined,
        downloadUrl: track.status === "Done" && track.filePath ? withBase(`/api/files/${track.id}`) : "",
      })),
    })),
    logs: session.logs.slice(-QUEUE_LOG_LIMIT),
    running: session.tabs.some((tab) => tab.running),
    format: session.format,
    videoQuality: session.videoQuality,
    browser: session.browser,
    useArchive: session.useArchive,
    concurrency: session.concurrency,
    summary: { done, failed, active, total: tracks.length, progress },
    downloadLimit: publicLimitState(sid, session.active.size),
  };
}

function playlistTab(session: SessionState, title: string, mode: DownloadMode): TabState {
  const key = sanitizeFolderName(title || "Playlist").toLowerCase();
  const existing = session.tabs.find(
    (tab) => tab.kind === "playlist" && tab.mode === mode && sanitizeFolderName(tab.name).toLowerCase() === key,
  );
  if (existing) return existing;
  const tab: TabState = {
    id: crypto.randomUUID(),
    kind: "playlist",
    name: title || "Playlist",
    mode,
    tracks: [],
    running: false,
    paused: false,
    stopping: false,
    stoppedByUser: false,
  };
  session.tabs.push(tab);
  return tab;
}

function singlesFor(session: SessionState, mode: DownloadMode): TabState {
  const id = MODE_SINGLES[mode];
  const existing = session.tabs.find((tab) => tab.id === id);
  if (existing) return existing;
  const created = singlesTab(mode);
  session.tabs.push(created);
  return created;
}

export async function addUrls(sid: string, urls: string[], mode: DownloadMode = "music") {
  if (urls.length === 0) throw new Error("Paste one or more YouTube song or playlist URLs.");
  if (urls.length > MAX_URLS) throw new Error(`Add at most ${MAX_URLS} URLs at a time.`);
  const binaries = checkBinaries();
  if (!binaries.ytdlp) throw new Error(binaries.message || "yt-dlp is not available.");
  const session = state(sid);
  let added = 0;
  const mediaKind = mode === "music" ? "audio" : "video";
  for (const url of urls) {
    log(session, `Resolving ${url}`);
    let tracks: Track[] = [];
    let output = "";
    for (const extractorArgs of [undefined, "youtube:player_client=default,web,android"]) {
      const result = await runCapture(
        binaries.ytdlp,
        expandArgs(url, cookieBrowser(session), extractorArgs, session.cookiesFile),
      );
      output = `${result.stdout}\n${result.stderr}`;
      tracks = tracksFromDump(result.stdout, url);
      if (tracks.length) break;
      const error = lastError(output);
      if (classifyError(error) === "private" || classifyError(error) === "unavailable") break;
    }
    if (!tracks.length) {
      const error = lastError(output) || "Could not read any tracks from this URL.";
      const failed = emptyTrack({
        id: crypto.randomUUID(),
        title: url,
        url,
        status: "Failed",
        error: classifyError(error) === "auth" && !signedIn(session) ? `${error} — Sign in to YouTube in Settings` : error,
        failLabel: shortStatus(error),
        tabId: MODE_SINGLES[mode],
        mediaKind,
        videoQuality: session.videoQuality,
      });
      singlesFor(session, mode).tracks.push(failed);
      log(session, failed.error);
      continue;
    }
    const kind = routeKind(url, tracks);
    const tab =
      kind === "playlist"
        ? playlistTab(session, tracks.find((track) => track.playlistTitle)?.playlistTitle || "Playlist", mode)
        : singlesFor(session, mode);
    for (const track of tracks) {
      assertQueueRoom(session);
      const safeUrl = track.url.startsWith("http://") || track.url.startsWith("https://") ? track.url : url;
      const queued = {
        ...track,
        url: safeUrl,
        quality: qualityLabel(mediaKind, mediaKind === "video" ? session.videoQuality : session.format),
        tabId: tab.id,
        mediaKind,
        videoQuality: session.videoQuality,
      } as Track;
      estimateTrack(queued, session.format, session.videoQuality);
      tab.tracks.push(queued);
      added += 1;
    }
    log(session, `Queued ${tracks.length} track(s) from ${url}`);
  }
  session.tabs = session.tabs.filter((tab) => tab.kind === "singles" || tab.tracks.length > 0);
  return { added, snapshot: snapshot(sid) };
}

export async function discoverUrls(sid: string, urls: string[]) {
  if (urls.length === 0) throw new Error("Paste one or more http(s) video or webpage URLs.");
  if (urls.length > MAX_URLS) throw new Error(`Add at most ${MAX_URLS} URLs at a time.`);
  const binaries = checkBinaries();
  if (!binaries.ytdlp) throw new Error(binaries.message || "yt-dlp is not available.");
  const session = state(sid);
  const found: Array<DiscoveredVideo & { pageUrl: string }> = [];
  const errors: string[] = [];
  for (const url of urls) {
    if (!(await isPublicHttpUrl(url))) {
      errors.push(`${url}: That URL is not a public http(s) address.`);
      continue;
    }
    log(session, `Searching ${url}`);
    const result = await discoverUrl(url, binaries.ytdlp, cookieBrowser(session), session.cookiesFile);
    if (!result.videos.length) {
      errors.push(result.error || "No videos were found on this page.");
      log(session, result.error || `No videos found on ${url}`);
      continue;
    }
    for (const video of result.videos) found.push({ ...video, pageUrl: url });
    log(session, `Found ${result.videos.length} video(s) on ${url}`);
  }
  return { videos: found, errors, snapshot: snapshot(sid) };
}

export function addDiscovered(
  sid: string,
  videos: Array<{ title?: string; url?: string; pageUrl?: string; playlistTitle?: string; playlistIndex?: number | null; videoId?: string; duration?: string; resolution?: string; source?: string }>,
  quality?: VideoQuality,
) {
  const session = state(sid);
  if (quality) session.videoQuality = quality;
  const chosen = videos.filter((video) => typeof video.url === "string" && video.url.startsWith("http"));
  if (!chosen.length) throw new Error("Select at least one video to download.");
  let added = 0;
  const playlist = chosen.length > 1 && chosen.some((video) => video.playlistTitle);
  const sourceUrl = String(chosen[0].pageUrl || chosen[0].url);
  const tracks: Track[] = chosen.map((video, index) =>
    emptyTrack({
      id: crypto.randomUUID(),
      title: String(video.title || video.url),
      url: String(video.url),
      playlistTitle: playlist ? String(video.playlistTitle || "Playlist") : "",
      playlistIndex: playlist ? Number(video.playlistIndex || index + 1) : null,
      mediaKind: "video",
      videoQuality: session.videoQuality,
      duration: String(video.duration || ""),
      durationSec: parseDurationSeconds(video.duration),
      resolution: String(video.resolution || ""),
      source: String(video.source || ""),
      quality: qualityLabel("video", session.videoQuality),
    }),
  );
  for (const track of tracks) estimateTrack(track, session.format, session.videoQuality);
  const kind = routeKind(sourceUrl, tracks);
  const tab =
    kind === "playlist"
      ? playlistTab(session, tracks.find((track) => track.playlistTitle)?.playlistTitle || "Playlist", "anywhere")
      : singlesFor(session, "anywhere");
  for (const track of tracks) {
    assertQueueRoom(session);
    tab.tracks.push({ ...track, tabId: tab.id });
    added += 1;
  }
  log(session, `Queued ${added} discovered video(s)`);
  return { added, snapshot: snapshot(sid) };
}

export function configure(
  sid: string,
  options: {
    format?: AudioFormat;
    videoQuality?: VideoQuality;
    browser?: CookieBrowser;
    useArchive?: boolean;
    concurrency?: number;
  },
) {
  const session = state(sid);
  if (options.format) {
    session.format = options.format;
    for (const track of allTracks(session)) {
      if (track.status === "Queued" && track.mediaKind !== "video") {
        track.quality = FORMAT_LABELS[options.format];
        if (!track.fileSizeExact) {
          track.fileSize = 0;
          estimateTrack(track, session.format, session.videoQuality);
        }
      }
    }
  }
  if (options.videoQuality) {
    session.videoQuality = options.videoQuality;
    for (const track of allTracks(session)) {
      if (track.status === "Queued" && track.mediaKind === "video") {
        track.videoQuality = options.videoQuality;
        track.quality = qualityLabel("video", options.videoQuality);
        if (!track.fileSizeExact) {
          track.fileSize = 0;
          estimateTrack(track, session.format, session.videoQuality);
        }
      }
    }
  }
  if (options.browser) session.browser = options.browser;
  if (typeof options.useArchive === "boolean") session.useArchive = options.useArchive;
  if (typeof options.concurrency === "number") {
    session.concurrency = Math.max(1, Math.min(4, Math.round(options.concurrency)));
  }
  return snapshot(sid);
}

export function startTab(sid: string, tabId: string) {
  const session = state(sid);
  const binaries = checkBinaries();
  if (!binaries.ok) throw new Error(binaries.message);
  const tab = findTab(session, tabId);
  if (!tab) throw new Error("That tab is gone.");
  if (tab.running) throw new Error("This tab is already downloading.");
  const pending = tab.tracks.filter((track) => track.status === "Queued" || track.status === "Failed");
  if (!pending.length) throw new Error("Add songs to this tab first.");
  if (!canStartDownload(sid, session.active.size)) {
    throw new Error("This browser session has reached its download limit.");
  }
  for (const track of pending) {
    track.status = "Queued";
    track.error = "";
    track.failLabel = "";
    track.progress = 0;
    track.speed = "";
    track.eta = "";
    track.archiveSkipped = false;
  }
  tab.running = true;
  tab.paused = false;
  tab.stopping = false;
  tab.stoppedByUser = false;
  pump(session);
  return snapshot(sid);
}

export function pauseTab(sid: string, tabId: string) {
  const tab = findTab(state(sid), tabId);
  if (!tab?.running) return snapshot(sid);
  tab.paused = !tab.paused;
  log(state(sid), tab.paused ? "Paused. Current downloads will finish, then the queue will wait." : "Resumed.");
  if (!tab.paused) pump(state(sid));
  return snapshot(sid);
}

export function stopTab(sid: string, tabId: string) {
  const session = state(sid);
  const tab = findTab(session, tabId);
  if (!tab) return snapshot(sid);
  tab.stopping = true;
  tab.stoppedByUser = true;
  tab.paused = false;
  for (const track of tab.tracks) {
    killProcessTree(session.active.get(track.id));
  }
  log(session, "Stopping downloads...");
  maybeIdle(session, tab);
  return snapshot(sid);
}

export function redownloadAnyway(sid: string, tabId: string, trackIds: string[]) {
  const session = state(sid);
  const tab = findTab(session, tabId);
  if (!tab) throw new Error("That tab is gone.");
  const ids = new Set(trackIds.filter((id) => typeof id === "string" && id));
  if (!ids.size) throw new Error("Select at least one track to download again.");
  let queued = 0;
  for (const track of tab.tracks) {
    if (!ids.has(track.id)) continue;
    if (!(track.archiveSkipped || track.error === "Already in archive")) continue;
    track.status = "Queued";
    track.error = "";
    track.failLabel = "";
    track.progress = 0;
    track.speed = "";
    track.eta = "";
    track.fileName = "";
    track.filePath = "";
    track.forceDownload = true;
    track.archiveSkipped = false;
    queued += 1;
  }
  if (!queued) throw new Error("None of the selected tracks were skipped from downloaded.txt.");
  if (!tab.running) return startTab(sid, tabId);
  pump(session);
  return snapshot(sid);
}

export function retryTab(sid: string, tabId: string) {
  const tab = findTab(state(sid), tabId);
  if (!tab) throw new Error("That tab is gone.");
  if (tab.running) throw new Error("Stop or wait for this tab before retrying.");
  const failed = tab.tracks.filter((track) => track.status === "Failed");
  if (!failed.length) throw new Error("There are no failed tracks to retry.");
  for (const track of failed) {
    track.status = "Queued";
    track.error = "";
    track.failLabel = "";
    track.progress = 0;
  }
  return startTab(sid, tabId);
}

export function removeTracks(sid: string, tabId: string, trackIds: string[]) {
  const session = state(sid);
  const tab = findTab(session, tabId);
  if (!tab) throw new Error("That tab is gone.");
  const ids = new Set(trackIds.filter((id) => typeof id === "string" && id));
  if (!ids.size) throw new Error("Select at least one track to remove.");
  for (const track of tab.tracks) {
    if (!ids.has(track.id)) continue;
    session.cancelled.add(track.id);
    killProcessTree(session.active.get(track.id));
  }
  tab.tracks = tab.tracks.filter((track) => !ids.has(track.id));
  return snapshot(sid);
}

export function clearTab(sid: string, tabId: string) {
  const tab = findTab(state(sid), tabId);
  if (!tab) throw new Error("That tab is gone.");
  if (tab.running) throw new Error("Stop or wait for this tab before clearing.");
  tab.tracks = tab.tracks.filter((track) => track.status !== "Done");
  tab.stoppedByUser = false;
  maybeCleanup();
  return snapshot(sid);
}

export function clearFailed(sid: string, tabId: string) {
  const tab = findTab(state(sid), tabId);
  if (!tab) throw new Error("That tab is gone.");
  tab.tracks = tab.tracks.filter((track) => track.status !== "Failed");
  return snapshot(sid);
}

export async function closeTab(sid: string, tabId: string, deleteFiles: boolean) {
  const session = state(sid);
  const tab = findTab(session, tabId);
  if (!tab || tab.kind === "singles") throw new Error("The Singles tab cannot be closed.");
  if (tabNeedsCloseConfirm(tab.tracks) || tab.running) {
    tab.stopping = true;
    tab.stoppedByUser = true;
    for (const track of tab.tracks) killProcessTree(session.active.get(track.id));
    const deadline = Date.now() + 6000;
    while ([...session.active.keys()].some((id) => tab.tracks.some((track) => track.id === id)) && Date.now() < deadline) {
      await new Promise((resolveWait) => setTimeout(resolveWait, 50));
    }
    await new Promise((resolveWait) => setTimeout(resolveWait, 400));
  }
  if (deleteFiles) {
    const root = resolve(session.outputDir);
    const folder = resolve(root, sanitizeFolderName(tab.name));
    if (folder !== root && folder.startsWith(root + sep) && existsSync(folder)) {
      rmSync(folder, { recursive: true, force: true });
    }
  }
  session.tabs = session.tabs.filter((item) => item.id !== tabId);
  return snapshot(sid);
}

export function saveCookies(sid: string, text: string) {
  const session = state(sid);
  const cleaned = text.replace(/^\uFEFF/, "");
  if (!cleaned.includes("\t") && !cleaned.toLowerCase().includes("youtube") && !cleaned.toLowerCase().includes("google")) {
    throw new Error("Upload a Netscape cookies.txt file exported for YouTube.");
  }
  if (cleaned.length > 1_000_000) throw new Error("The cookies file is too large.");
  mkdirSync(session.outputDir, { recursive: true });
  const path = join(session.outputDir, "cookies.txt");
  writeFileSync(path, cleaned, "utf8");
  session.cookiesFile = path;
  session.browser = "none";
  return snapshot(sid);
}

export function clearCookies(sid: string) {
  const session = state(sid);
  if (session.cookiesFile && existsSync(session.cookiesFile)) rmSync(session.cookiesFile, { force: true });
  session.cookiesFile = "";
  return snapshot(sid);
}

export async function testSignIn(sid: string): Promise<{ ok: boolean; message: string; snapshot: ReturnType<typeof snapshot> }> {
  const session = state(sid);
  const binaries = checkBinaries();
  if (!binaries.ytdlp) throw new Error(binaries.message || "yt-dlp is not available.");
  const args = [
    "--skip-download",
    "--no-warnings",
    "--print",
    "%(id)s",
    ...(session.cookiesFile ? ["--cookies", session.cookiesFile] : []),
    "https://www.youtube.com/watch?v=jNQXAC9IVRw",
  ];
  const result = await runCapture(binaries.ytdlp, args, 45000);
  const output = `${result.stdout}\n${result.stderr}`.trim();
  const ok = result.code === 0 && Boolean(result.stdout.trim());
  return { ok, message: output || `yt-dlp exited with code ${result.code}`, snapshot: snapshot(sid) };
}

export function resolveDownload(sid: string, trackId: string): { path: string; fileName: string } | null {
  if (!/^[0-9a-f-]{36}$/i.test(trackId)) return null;
  const found = findTrack(state(sid), trackId);
  if (!found || found.track.status !== "Done" || !found.track.filePath) return null;
  const outputRoot = realpathSync(state(sid).outputDir);
  let resolved: string;
  try {
    resolved = realpathSync(found.track.filePath);
  } catch {
    return null;
  }
  if (resolved !== outputRoot && !resolved.startsWith(outputRoot + sep)) return null;
  return { path: resolved, fileName: found.track.fileName || basename(resolved) };
}

export function resolveTabZip(sid: string, tabId: string): Array<{ path: string; name: string }> {
  const session = state(sid);
  const tab = findTab(session, tabId);
  if (!tab) return [];
  const files: Array<{ path: string; name: string }> = [];
  for (const track of tab.tracks) {
    if (track.status !== "Done" || !track.filePath) continue;
    const resolved = resolveDownload(sid, track.id);
    if (resolved) files.push({ path: resolved.path, name: resolved.fileName });
  }
  return files;
}

function activeCount(session: SessionState): number {
  return session.active.size;
}

function pump(session: SessionState) {
  for (const tab of session.tabs) {
    if (!tab.running || tab.paused || tab.stopping) {
      maybeIdle(session, tab);
      continue;
    }
    const pending = tab.tracks.filter((track) => track.status === "Queued" && !session.active.has(track.id));
    while (pending.length && activeCount(session) < session.concurrency && !tab.paused && !tab.stopping) {
      if (!canStartDownload(session.sid, session.active.size)) {
        log(session, "This browser session has reached its download limit.");
        tab.running = false;
        break;
      }
      const track = pending.shift();
      if (!track) break;
      void downloadTrack(session, tab, track);
    }
    maybeIdle(session, tab);
  }
}

function maybeIdle(session: SessionState, tab: TabState) {
  const tabActive = tab.tracks.some((track) => session.active.has(track.id));
  if (tabActive) return;
  if (tab.stopping || (tab.running && !tab.paused && !tab.tracks.some((track) => track.status === "Queued"))) {
    tab.running = false;
    tab.stopping = false;
    log(session, `${tab.kind === "singles" ? "Singles" : tab.name} finished.`);
    pump(session);
  }
}

async function downloadTrack(session: SessionState, tab: TabState, track: Track) {
  const binaries = checkBinaries();
  if (!binaries.ytdlp || !binaries.ffmpeg) {
    track.status = "Failed";
    track.error = binaries.message;
    return;
  }
  let last = "Download failed.";
  for (let attempt = 0; attempt < 3; attempt += 1) {
    if (session.cancelled.has(track.id) || !tab.tracks.some((item) => item.id === track.id)) {
      session.cancelled.delete(track.id);
      maybeIdle(session, tab);
      pump(session);
      return;
    }
    if (tab.stopping) {
      track.status = "Queued";
      return;
    }
    track.status = attempt === 0 ? "Downloading" : "Retrying (fallback)";
    if (attempt > 0) log(session, `Retrying ${track.title} with fallback ${attempt + 1}/3`);
    const result = await runDownload(session, track, binaries.ytdlp, binaries.ffmpeg, true, attempt);
    if (result.stopped) {
      if (!session.cancelled.has(track.id) && tab.tracks.some((item) => item.id === track.id)) {
        track.status = "Queued";
      }
      session.cancelled.delete(track.id);
      maybeIdle(session, tab);
      pump(session);
      return;
    }
    if (result.ok) {
      track.status = "Done";
      track.progress = 100;
      track.error = result.note;
      track.archiveSkipped = result.note === "Already in archive";
      if (result.note !== "Already in archive") track.forceDownload = false;
      noteCompletedDownload(session, tab, track, result.note);
      scheduleNext(session, result.note !== "Already in archive");
      return;
    }
    last = result.error;
    if (looksLikeThumbnailFailure(result.output)) {
      log(session, `Thumbnail embedding failed for ${track.title}; retrying without thumbnail.`);
      const retry = await runDownload(session, track, binaries.ytdlp, binaries.ffmpeg, false, attempt);
      if (retry.stopped) {
        if (!session.cancelled.has(track.id) && tab.tracks.some((item) => item.id === track.id)) {
          track.status = "Queued";
        }
        session.cancelled.delete(track.id);
        maybeIdle(session, tab);
        pump(session);
        return;
      }
      if (retry.ok) {
        track.status = "Done";
        track.progress = 100;
        track.error = "Saved without thumbnail";
        noteCompletedDownload(session, tab, track, "Saved without thumbnail");
        scheduleNext(session, true);
        return;
      }
      last = retry.error;
    }
    if (!shouldRetry(last, signedIn(session))) break;
  }
  track.status = "Failed";
  track.failLabel = shortStatus(last);
  if (classifyError(last) === "auth" && !signedIn(session)) {
    track.error = `${last} — Sign in to YouTube in Settings`;
  } else if (chromeCookieProblem(last) && (session.browser === "chrome" || session.browser === "edge")) {
    track.error = `${last} — System Chrome or Edge locked its cookies. Upload cookies.txt in Settings.`;
  } else {
    track.error = last;
  }
  scheduleNext(session, false);
}

function scheduleNext(session: SessionState, delay: boolean) {
  const wait = delay ? session.delaySeconds * 1000 : 0;
  setTimeout(() => pump(session), wait);
}

function runDownload(
  session: SessionState,
  track: Track,
  ytdlp: string,
  ffmpeg: string,
  embedThumbnail: boolean,
  attempt: number,
): Promise<{ ok: boolean; stopped: boolean; error: string; note: string; output: string }> {
  const tab = findTab(session, track.tabId);
  const args = downloadArgs({
    track,
    outputDir: session.outputDir,
    ffmpeg,
    format: session.format,
    browser: cookieBrowser(session),
    cookiesFile: session.cookiesFile,
    useArchive: session.useArchive && !track.forceDownload,
    attempt,
    embedThumbnail,
    mediaKind: track.mediaKind,
    videoQuality: track.videoQuality || session.videoQuality,
  });
  log(session, `$ ${ytdlp} ${args.join(" ")}`);
  return new Promise((resolvePromise) => {
    const spawnOptions = downloadSpawnOptions();
    spawnOptions.env = utf8ChildEnv(spawnOptions.env);
    const mediaSnapshot = snapshotMedia(session.outputDir);
    const child = spawn(ytdlp, args, spawnOptions);
    session.active.set(track.id, child);
    let pending = "";
    let collected = "";
    let finishedPath = "";
    let skipped = false;
    let stalled = false;
    let settled = false;
    let lastActivity = Date.now();
    const stallMs = stallTimeoutMs();
    const stallTimer = setInterval(() => {
      if (Date.now() - lastActivity < stallMs) return;
      stalled = true;
      log(session, `ERROR: Download stalled after ${Math.round(stallMs / 1000)}s with no yt-dlp/ffmpeg output.`);
      killProcessTree(child);
    }, Math.min(1000, Math.max(50, Math.floor(stallMs / 3))));
    stallTimer.unref?.();
    const onChunk = (chunk: Buffer | string) => {
      lastActivity = Date.now();
      pending += Buffer.isBuffer(chunk) ? chunk.toString("utf8") : String(chunk);
      const lines = pending.split(/\r?\n/);
      pending = lines.pop() ?? "";
      for (const line of lines) {
        collected += `${line}\n`;
        if (!line.trim()) continue;
        log(session, line);
        const update = parseProgressLine(line);
        if (update.quality) track.quality = update.quality;
        if (update.converting) track.status = "Converting";
        if (typeof update.percent === "number") track.progress = update.percent;
        if (update.speed) track.speed = update.speed;
        if (update.eta) track.eta = update.eta;
        if (update.finishedPath) finishedPath = update.finishedPath;
        if (update.alreadyDone) skipped = true;
      }
    };
    child.stdout?.on("data", onChunk);
    child.stderr?.on("data", onChunk);
    const finish = (payload: { ok: boolean; stopped: boolean; error: string; note: string; output: string }) => {
      if (settled) return;
      settled = true;
      clearInterval(stallTimer);
      session.active.delete(track.id);
      resolvePromise(payload);
    };
    child.on("error", (error) => {
      finish({ ok: false, stopped: false, error: error.message, note: "", output: collected });
    });
    child.on("close", (code) => {
      if (session.cancelled.has(track.id) || !tab?.tracks.some((item) => item.id === track.id)) {
        finish({ ok: false, stopped: true, error: "Removed", note: "", output: collected });
        return;
      }
      if (tab?.stopping) {
        finish({ ok: false, stopped: true, error: "Stopped", note: "", output: collected });
        return;
      }
      if (stalled) {
        finish({
          ok: false,
          stopped: false,
          error: `Download stalled after ${Math.round(stallMs / 1000)}s with no yt-dlp/ffmpeg output.`,
          note: "",
          output: collected,
        });
        return;
      }
      const archived = session.useArchive && !track.forceDownload && trackInArchive(session, track);
      if (skipped || (archived && !finishedPath && !track.filePath)) {
        finish({ ok: true, stopped: false, error: "", note: "Already in archive", output: collected });
        return;
      }
      if (code === 0) {
        attachFile(session, track, finishedPath, mediaSnapshot);
        finish({ ok: true, stopped: false, error: "", note: "", output: collected });
        return;
      }
      finish({
        ok: false,
        stopped: false,
        error: lastError(collected) || `yt-dlp exited with code ${code}`,
        note: "",
        output: collected,
      });
    });
  });
}

function noteCompletedDownload(session: SessionState, tab: TabState, track: Track, note: string) {
  if (note === "Already in archive" && !track.filePath) return;
  try {
    recordCompletedDownload({
      id: crypto.randomUUID(),
      timestamp: new Date().toISOString(),
      title: track.title,
      url: track.url,
      filename: track.fileName || (track.filePath ? track.filePath.split(/[/\\]/).pop() || "" : ""),
      mode: tab.mode,
      format: track.mediaKind === "video" ? track.videoQuality || session.videoQuality : session.format,
      sizeBytes: track.fileSizeExact ? track.fileSize : track.fileSize > 0 && track.filePath ? track.fileSize : 0,
      sessionId: session.sid,
      status: "Done",
    });
  } catch {
    // History must never break a finished download.
  }
}

export function attachFile(session: { outputDir: string; tabs: Array<{ tracks: Track[] }>; format: string }, track: Track, hinted: string, snapshot?: MediaSnapshot) {
  const ext = track.mediaKind === "video" ? "mp4" : session.format === "original" ? "m4a" : session.format;
  const assigned = session.tabs.flatMap((tab) => tab.tracks).filter((item) => item.id !== track.id && item.filePath).map((item) => item.filePath);
  const attached = attachDownloadedFile({
    outputDir: session.outputDir,
    hinted,
    expectedExt: ext,
    assigned,
    snapshot,
  });
  if (!attached) return;
  track.filePath = attached.filePath;
  track.fileName = attached.fileName;
  if (attached.sizeBytes > 0) {
    track.fileSize = attached.sizeBytes;
    track.fileSizeExact = true;
  } else {
    track.fileSizeExact = false;
  }
  maybeCleanup();
}

export async function updateYtdlp(sid: string): Promise<string> {
  const session = state(sid);
  const binaries = checkBinaries();
  if (!binaries.ytdlp) throw new Error(binaries.message || "yt-dlp is not available.");
  log(session, `$ ${binaries.ytdlp} -U`);
  const result = await runCapture(binaries.ytdlp, ["-U"], 120000);
  const text = `${result.stdout}\n${result.stderr}`.trim() || "Update finished with no output.";
  log(session, text);
  invalidateBinaryCache();
  return text;
}

function trackInArchive(session: SessionState, track: Track): boolean {
  const archive = join(session.outputDir, "downloaded.txt");
  if (!existsSync(archive)) return false;
  const videoId = videoIdFromUrl(track.url);
  if (!videoId) return false;
  try {
    return readFileSync(archive, "utf8")
      .split(/\r?\n/)
      .some((line) => line.trim().endsWith(videoId) || line.includes(` ${videoId}`));
  } catch {
    return false;
  }
}

export function sessionHasPlaylistUrl(url: string): boolean {
  return looksLikePlaylist(url);
}
