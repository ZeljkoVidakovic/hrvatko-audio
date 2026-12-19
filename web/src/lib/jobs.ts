import { spawn, type ChildProcess } from "node:child_process";
import { existsSync, realpathSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join, resolve, sep } from "node:path";
import { checkBinaries } from "@/lib/binaries";
import {
  downloadArgs,
  ensureDir,
  expandArgs,
  FORMAT_LABELS,
  lastError,
  looksLikeThumbnailFailure,
  parseProgressLine,
  runCapture,
  tracksFromDump,
  type AudioFormat,
  type CookieBrowser,
  type Track,
} from "@/lib/ytdlp";

type QueueState = {
  tracks: Track[];
  logs: string[];
  running: boolean;
  paused: boolean;
  stopping: boolean;
  format: AudioFormat;
  browser: CookieBrowser;
  useArchive: boolean;
  delaySeconds: number;
  concurrency: number;
  outputDir: string;
  active: Map<string, ChildProcess>;
};

const MAX_URLS = 20;
const MAX_TRACKS = 100;
const MAX_LOGS = 500;

function createState(): QueueState {
  const outputDir = join(tmpdir(), "hrvatko-web");
  ensureDir(outputDir);
  return {
    tracks: [],
    logs: [],
    running: false,
    paused: false,
    stopping: false,
    format: "mp3",
    browser: "none",
    useArchive: true,
    delaySeconds: 2.5,
    concurrency: 2,
    outputDir,
    active: new Map(),
  };
}

const globalStore = globalThis as typeof globalThis & { __hrvatkoQueue?: QueueState };

function state(): QueueState {
  if (!globalStore.__hrvatkoQueue) globalStore.__hrvatkoQueue = createState();
  return globalStore.__hrvatkoQueue;
}

function log(line: string) {
  const queue = state();
  queue.logs.push(line);
  if (queue.logs.length > MAX_LOGS) queue.logs.splice(0, queue.logs.length - MAX_LOGS);
}

export function snapshot() {
  const queue = state();
  const binaries = checkBinaries();
  const done = queue.tracks.filter((track) => track.status === "Done").length;
  const failed = queue.tracks.filter((track) => track.status === "Failed").length;
  const active = queue.tracks.filter((track) =>
    ["Downloading", "Retrying (fallback)", "Converting"].includes(track.status),
  ).length;
  const progress =
    queue.tracks.length === 0
      ? 0
      : Math.round(
          queue.tracks.reduce((sum, track) => sum + (track.status === "Done" ? 100 : track.progress), 0) /
            queue.tracks.length,
        );
  return {
    binaries,
    tracks: queue.tracks.map((track) => ({
      ...track,
      filePath: undefined,
      downloadUrl: track.status === "Done" && track.filePath ? `/api/files/${track.id}` : "",
    })),
    logs: queue.logs,
    running: queue.running,
    paused: queue.paused,
    format: queue.format,
    browser: queue.browser,
    useArchive: queue.useArchive,
    summary: { done, failed, active, total: queue.tracks.length, progress },
  };
}

export async function addUrls(urls: string[], browser: CookieBrowser) {
  if (urls.length === 0) throw new Error("Paste one or more YouTube song or playlist URLs.");
  if (urls.length > MAX_URLS) throw new Error(`Add at most ${MAX_URLS} URLs at a time.`);
  const binaries = checkBinaries();
  if (!binaries.ytdlp) throw new Error(binaries.message || "yt-dlp is not available.");
  const queue = state();
  queue.browser = browser;
  let added = 0;
  for (const url of urls) {
    log(`Resolving ${url}`);
    let tracks: Track[] = [];
    let output = "";
    for (const extractorArgs of [undefined, "youtube:player_client=default,web,android"]) {
      const result = await runCapture(binaries.ytdlp, expandArgs(url, browser, extractorArgs));
      output = `${result.stdout}\n${result.stderr}`;
      tracks = tracksFromDump(result.stdout, url);
      if (tracks.length) break;
    }
    if (!tracks.length) {
      const failed: Track = {
        id: crypto.randomUUID(),
        title: url,
        url,
        playlistTitle: "",
        playlistIndex: null,
        quality: "",
        progress: 0,
        speed: "",
        eta: "",
        status: "Failed",
        error: lastError(output) || "Could not read any tracks from this URL.",
        fileName: "",
        filePath: "",
      };
      queue.tracks.push(failed);
      log(failed.error);
      continue;
    }
    for (const track of tracks) {
      if (queue.tracks.length >= MAX_TRACKS) {
        throw new Error(`The queue can hold at most ${MAX_TRACKS} tracks.`);
      }
      const safeUrl = track.url.startsWith("https://") ? track.url : url;
      queue.tracks.push({ ...track, url: safeUrl, quality: FORMAT_LABELS[queue.format] });
      added += 1;
    }
    log(`Queued ${tracks.length} track(s) from ${url}`);
  }
  return { added, snapshot: snapshot() };
}

export function configure(options: {
  format?: AudioFormat;
  browser?: CookieBrowser;
  useArchive?: boolean;
}) {
  const queue = state();
  if (options.format) {
    queue.format = options.format;
    for (const track of queue.tracks) {
      if (track.status === "Queued" && (!track.quality || Object.values(FORMAT_LABELS).includes(track.quality))) {
        track.quality = FORMAT_LABELS[options.format];
      }
    }
  }
  if (options.browser) queue.browser = options.browser;
  if (typeof options.useArchive === "boolean") queue.useArchive = options.useArchive;
  return snapshot();
}

export function startQueue() {
  const queue = state();
  const binaries = checkBinaries();
  if (!binaries.ok) throw new Error(binaries.message);
  if (queue.running) throw new Error("A download queue is already running.");
  const pending = queue.tracks.filter((track) => track.status === "Queued" || track.status === "Failed");
  if (!pending.length) throw new Error("Add songs to the queue first.");
  for (const track of pending) {
    track.status = "Queued";
    track.error = "";
    track.progress = 0;
    track.speed = "";
    track.eta = "";
  }
  queue.running = true;
  queue.paused = false;
  queue.stopping = false;
  pump();
  return snapshot();
}

export function pauseQueue() {
  const queue = state();
  if (!queue.running) return snapshot();
  queue.paused = true;
  log("Paused. Current downloads will finish, then the queue will wait.");
  return snapshot();
}

export function resumeQueue() {
  const queue = state();
  if (!queue.running) return snapshot();
  queue.paused = false;
  log("Resumed.");
  pump();
  return snapshot();
}

export function stopQueue() {
  const queue = state();
  queue.stopping = true;
  queue.paused = false;
  for (const child of queue.active.values()) {
    child.kill("SIGTERM");
  }
  log("Stopping downloads...");
  maybeIdle();
  return snapshot();
}

export function retryFailed() {
  const queue = state();
  if (queue.running) throw new Error("Stop or wait for the queue before retrying.");
  const failed = queue.tracks.filter((track) => track.status === "Failed");
  if (!failed.length) throw new Error("There are no failed tracks to retry.");
  for (const track of failed) {
    track.status = "Queued";
    track.error = "";
    track.progress = 0;
  }
  return startQueue();
}

export function clearCompleted() {
  const queue = state();
  if (queue.running) throw new Error("Stop or wait for the queue before clearing.");
  queue.tracks = queue.tracks.filter((track) => track.status !== "Done");
  return snapshot();
}

export function resolveDownload(trackId: string): { path: string; fileName: string } | null {
  if (!/^[0-9a-f-]{36}$/i.test(trackId)) return null;
  const track = state().tracks.find((item) => item.id === trackId);
  if (!track || track.status !== "Done" || !track.filePath) return null;
  const outputRoot = realpathSync(state().outputDir);
  let resolved: string;
  try {
    resolved = realpathSync(track.filePath);
  } catch {
    return null;
  }
  if (resolved !== outputRoot && !resolved.startsWith(outputRoot + sep)) return null;
  return { path: resolved, fileName: track.fileName || basename(resolved) };
}

function pump() {
  const queue = state();
  if (!queue.running || queue.paused || queue.stopping) {
    maybeIdle();
    return;
  }
  const pending = queue.tracks.filter(
    (track) => track.status === "Queued" && !queue.active.has(track.id),
  );
  while (pending.length && queue.active.size < queue.concurrency && !queue.paused && !queue.stopping) {
    const track = pending.shift();
    if (!track) break;
    void downloadTrack(track);
  }
  maybeIdle();
}

function maybeIdle() {
  const queue = state();
  if (queue.active.size) return;
  if (queue.stopping || (queue.running && !queue.paused && !queue.tracks.some((track) => track.status === "Queued"))) {
    queue.running = false;
    queue.stopping = false;
    log("Queue finished.");
  } else if (queue.paused && !queue.active.size) {
    log("Queue paused.");
  }
}

async function downloadTrack(track: Track) {
  const queue = state();
  const binaries = checkBinaries();
  if (!binaries.ytdlp || !binaries.ffmpeg) {
    track.status = "Failed";
    track.error = binaries.message;
    return;
  }
  let last = "Download failed.";
  for (let attempt = 0; attempt < 3; attempt += 1) {
    if (queue.stopping) {
      track.status = "Queued";
      return;
    }
    track.status = attempt === 0 ? "Downloading" : "Retrying (fallback)";
    if (attempt > 0) log(`Retrying ${track.title} with fallback ${attempt + 1}/3`);
    const result = await runDownload(track, binaries.ytdlp, binaries.ffmpeg, true, attempt);
    if (result.stopped) {
      track.status = "Queued";
      maybeIdle();
      return;
    }
    if (result.ok) {
      track.status = "Done";
      track.progress = 100;
      track.error = result.note;
      scheduleNext(result.note !== "Already in archive");
      return;
    }
    last = result.error;
    if (looksLikeThumbnailFailure(result.output)) {
      log(`Thumbnail embedding failed for ${track.title}; retrying without thumbnail.`);
      const retry = await runDownload(track, binaries.ytdlp, binaries.ffmpeg, false, attempt);
      if (retry.stopped) {
        track.status = "Queued";
        maybeIdle();
        return;
      }
      if (retry.ok) {
        track.status = "Done";
        track.progress = 100;
        track.error = "Saved without thumbnail";
        scheduleNext(true);
        return;
      }
      last = retry.error;
    }
  }
  track.status = "Failed";
  track.error = last;
  scheduleNext(false);
}

function scheduleNext(delay: boolean) {
  const queue = state();
  const wait = delay ? queue.delaySeconds * 1000 : 0;
  setTimeout(() => pump(), wait);
}

function runDownload(
  track: Track,
  ytdlp: string,
  ffmpeg: string,
  embedThumbnail: boolean,
  attempt: number,
): Promise<{ ok: boolean; stopped: boolean; error: string; note: string; output: string }> {
  const queue = state();
  const args = downloadArgs({
    track,
    outputDir: queue.outputDir,
    ffmpeg,
    format: queue.format,
    browser: queue.browser,
    useArchive: queue.useArchive,
    attempt,
    embedThumbnail,
  });
  log(`$ ${ytdlp} ${args.join(" ")}`);
  return new Promise((resolvePromise) => {
    const child = spawn(ytdlp, args, { windowsHide: true });
    queue.active.set(track.id, child);
    let pending = "";
    let collected = "";
    let finishedPath = "";
    let skipped = false;
    const onChunk = (chunk: Buffer | string) => {
      pending += String(chunk);
      const lines = pending.split(/\r?\n/);
      pending = lines.pop() ?? "";
      for (const line of lines) {
        collected += `${line}\n`;
        if (!line.trim()) continue;
        log(line);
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
    child.on("close", (code) => {
      queue.active.delete(track.id);
      if (queue.stopping) {
        resolvePromise({ ok: false, stopped: true, error: "Stopped", note: "", output: collected });
        return;
      }
      if (skipped) {
        resolvePromise({ ok: true, stopped: false, error: "", note: "Already in archive", output: collected });
        return;
      }
      if (code === 0) {
        attachFile(track, finishedPath);
        resolvePromise({ ok: true, stopped: false, error: "", note: "", output: collected });
        return;
      }
      resolvePromise({
        ok: false,
        stopped: false,
        error: lastError(collected) || `yt-dlp exited with code ${code}`,
        note: "",
        output: collected,
      });
    });
  });
}

function attachFile(track: Track, hinted: string) {
  const queue = state();
  const candidates = [hinted, hinted.replace(/\.[^.]+$/, `.${queue.format === "original" ? "m4a" : queue.format}`)];
  for (const candidate of candidates) {
    if (candidate && existsSync(candidate)) {
      const resolved = resolve(candidate);
      track.filePath = resolved;
      track.fileName = basename(resolved);
      return;
    }
  }
}

export async function updateYtdlp(): Promise<string> {
  const binaries = checkBinaries();
  if (!binaries.ytdlp) throw new Error(binaries.message || "yt-dlp is not available.");
  log(`$ ${binaries.ytdlp} -U`);
  const result = await runCapture(binaries.ytdlp, ["-U"], 120000);
  const text = `${result.stdout}\n${result.stderr}`.trim() || "Update finished with no output.";
  log(text);
  return text;
}
