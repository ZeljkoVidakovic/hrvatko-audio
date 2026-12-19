"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { Textarea } from "@/components/ui/textarea";
import { withBase } from "@/lib/base-path";
import { DONATION, EXE_URL, RELEASES_URL } from "@/lib/hub30";
import { formatSize, queueSize } from "@/lib/sizes";

type SiteDonation = {
  titleEn: string;
  titleHr: string;
  messageEn: string;
  messageHr: string;
  recipient: string;
  iban: string;
  model: string;
  amount: string;
  description: string;
  email: string;
  exeUrl: string;
  barcode: string;
};
import { t, type Lang } from "@/lib/i18n";
import { tabNeedsCloseConfirm, tabTitle } from "@/lib/queues";

type Track = {
  id: string;
  title: string;
  url: string;
  playlistTitle: string;
  quality: string;
  progress: number;
  speed: string;
  eta: string;
  status: string;
  error: string;
  failLabel: string;
  downloadUrl: string;
  archiveSkipped?: boolean;
  duration?: string;
  durationSec?: number;
  fileSize?: number;
  fileSizeExact?: boolean;
  mediaKind?: string;
  videoQuality?: string;
};

type SortKey = "title" | "progress" | "status";

type Mode = "music" | "video" | "anywhere";
type VideoQuality = "best" | "2160" | "1440" | "1080" | "720" | "480" | "360";

type DiscoveredVideo = {
  title: string;
  url: string;
  duration: string;
  resolution: string;
  source: string;
  videoId: string;
  playlistTitle: string;
  playlistIndex: number | null;
  pageUrl: string;
};

type Tab = {
  id: string;
  kind: "singles" | "playlist";
  name: string;
  mode: Mode;
  running: boolean;
  paused: boolean;
  state: "idle" | "ongoing" | "stopped" | "done";
  tracks: Track[];
};

type Snapshot = {
  binaries: { ok: boolean; message: string };
  signedIn: boolean;
  tabs: Tab[];
  logs: string[];
  running: boolean;
  format: "mp3" | "original" | "flac";
  videoQuality: VideoQuality;
  useArchive: boolean;
  concurrency: number;
  error?: string;
  downloadLimit?: {
    maxDownloadsPerSession: number;
    updatedAt: string;
    sessionDownloadedCount: number;
    remainingDownloads: number | null;
  };
};

type PublicLimit = {
  maxDownloadsPerSession: number;
  updatedAt: string;
  sessionDownloadedCount: number;
  remainingDownloads: number | null;
};

const ACTIVE_STATUSES = new Set(["Downloading", "Retrying (fallback)", "Converting"]);

const MODE_SINGLES: Record<Mode, string> = {
  music: "singles",
  video: "video-singles",
  anywhere: "anywhere-singles",
};

const VIDEO_QUALITIES: VideoQuality[] = ["best", "2160", "1440", "1080", "720", "480", "360"];

const STATUS_KEY: Record<string, string> = {
  Queued: "status_queued",
  Downloading: "status_downloading",
  "Retrying (fallback)": "status_retrying",
  Converting: "status_converting",
  Done: "status_done",
  Failed: "status_failed",
  "Private video": "status_private",
  Unavailable: "status_unavailable",
};

const STATUS_CLASS: Record<string, string> = {
  Queued: "text-muted-foreground",
  Downloading: "text-sky-400",
  "Retrying (fallback)": "text-amber-400",
  Converting: "text-violet-300",
  Done: "text-emerald-400",
  Failed: "text-red-400",
  "Private video": "text-red-400",
  Unavailable: "text-red-400",
};

async function readSnapshot(response: Response): Promise<Snapshot> {
  const data = (await response.json()) as Snapshot;
  if (!response.ok) throw new Error(data.error || "Request failed.");
  return data;
}

function tabClass(state: Tab["state"], selected: boolean): string {
  if (state === "ongoing") return "animate-pulse border-cyan-300 bg-cyan-800 text-cyan-50";
  if (state === "stopped") return "border-[#ef4444] bg-[#991b1b] text-white";
  if (state === "done") return "border-[#22c55e] bg-[#166534] text-white";
  return selected ? "border-zinc-500 bg-zinc-800 text-white" : "border-zinc-700 bg-zinc-900 text-zinc-300";
}

export function Downloader() {
  const [lang, setLang] = useState<Lang>("en");
  const [mode, setMode] = useState<Mode>("music");
  const [urls, setUrls] = useState("");
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [activeId, setActiveId] = useState("singles");
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const [addingCount, setAddingCount] = useState(0);
  const [searching, setSearching] = useState(false);
  const [picker, setPicker] = useState<DiscoveredVideo[] | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [logOpen, setLogOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState<"general" | "youtube" | "instructions">("general");
  const [instrLang, setInstrLang] = useState<Lang>("en");
  const [closeTab, setCloseTab] = useState<Tab | null>(null);
  const [deleteFiles, setDeleteFiles] = useState(false);
  const [authMessage, setAuthMessage] = useState("");
  const [donateOpen, setDonateOpen] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [sortKey, setSortKey] = useState<SortKey | null>(null);
  const [sortDesc, setSortDesc] = useState(false);
  const [activeFirst, setActiveFirst] = useState(false);
  const [limitState, setLimitState] = useState<PublicLimit | null>(null);
  const [downloadAllOpen, setDownloadAllOpen] = useState(false);
  const [copied, setCopied] = useState("");
  const [site, setSite] = useState<SiteDonation | null>(null);
  const [donateToast, setDonateToast] = useState<{ count: number } | null>(null);
  const countedDone = useRef<Set<string>>(new Set());
  const logRef = useRef<HTMLPreElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const queueInFlight = useRef(false);
  const runningRef = useRef(false);
  const dismissedArchive = useRef<Set<string>>(new Set());
  const [archivePrompt, setArchivePrompt] = useState<Track[] | null>(null);
  runningRef.current = Boolean(snapshot?.running);

  async function refresh() {
    if (queueInFlight.current) return snapshot;
    queueInFlight.current = true;
    try {
      const next = await readSnapshot(await fetch(withBase("/api/queue"), { credentials: "same-origin" }));
      setSnapshot(next);
      return next;
    } finally {
      queueInFlight.current = false;
    }
  }

  useEffect(() => {
    const timer = window.setTimeout(() => {
      const saved = window.localStorage.getItem("hrvatko-lang");
      if (saved === "hr" || saved === "en") {
        setLang(saved);
        setInstrLang(saved);
      }
      if (window.localStorage.getItem("hrvatko-active-first") === "1") setActiveFirst(true);
      const storedCount = Number(window.localStorage.getItem("hrvatko_total_downloads") || "0");
      try {
        const storedIds = JSON.parse(window.localStorage.getItem("hrvatko_counted_download_ids") || "[]") as unknown;
        if (Array.isArray(storedIds)) {
          countedDone.current = new Set(storedIds.filter((id): id is string => typeof id === "string"));
        }
      } catch {
        countedDone.current = new Set();
      }
      if (Number.isFinite(storedCount) && storedCount > 0) {
        setDonateToast({ count: storedCount });
      }
      refresh().catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load the queue."));
      fetch(withBase("/api/site-config"), { credentials: "same-origin" })
        .then((response) => response.json())
        .then((data: SiteDonation) => setSite(data))
        .catch(() => undefined);
      void refreshLimit(true);
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  async function refreshLimit(visit = false) {
    const response = await fetch(withBase(`/api/settings/public${visit ? "?visit=1" : ""}`), {
      credentials: "same-origin",
    });
    if (!response.ok) return;
    const data = (await response.json()) as PublicLimit;
    setLimitState(data);
  }

  useEffect(() => {
    const beat = () => {
      if (document.hidden) return;
      void refreshLimit(false);
    };
    const timer = window.setInterval(beat, 15000);
    const onFocus = () => {
      void refreshLimit(false);
    };
    const onVisible = () => {
      if (!document.hidden) void refreshLimit(false);
    };
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, []);

  useEffect(() => {
    if (!snapshot?.running) return;
    let timer = 0;
    const poll = () => {
      if (document.hidden || !runningRef.current) return;
      void refresh().catch(() => undefined);
    };
    const schedule = () => {
      window.clearTimeout(timer);
      if (document.hidden || !runningRef.current) return;
      timer = window.setTimeout(() => {
        poll();
        schedule();
      }, 1500);
    };
    const onVisible = () => {
      if (document.hidden) {
        window.clearTimeout(timer);
        return;
      }
      poll();
      schedule();
    };
    schedule();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [snapshot?.running]);

  useEffect(() => {
    if (!snapshot?.useArchive) return;
    const skipped = snapshot.tabs.flatMap((tab) =>
      tab.tracks.filter(
        (track) =>
          track.status === "Done" &&
          (track.archiveSkipped || track.error === "Already in archive") &&
          !track.downloadUrl &&
          !dismissedArchive.current.has(track.id),
      ),
    );
    if (skipped.length) setArchivePrompt(skipped);
  }, [snapshot]);

  async function post(path: string, body?: unknown) {
    setBusy(true);
    setError("");
    try {
      const next = await readSnapshot(
        await fetch(withBase(path), {
          method: "POST",
          credentials: "same-origin",
          headers: body ? { "Content-Type": "application/json" } : undefined,
          body: body ? JSON.stringify(body) : undefined,
        }),
      );
      setSnapshot(next);
      return next;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed.");
      return null;
    } finally {
      setBusy(false);
    }
  }

  const modeTabs = (snapshot?.tabs ?? []).filter((tab) => (tab.mode || "music") === mode);
  const active = modeTabs.find((tab) => tab.id === activeId) ?? modeTabs[0];
  const logText = useMemo(() => snapshot?.logs.join("\n") ?? "", [snapshot?.logs]);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [logText, logOpen]);

  useEffect(() => {
    if (!snapshot) return;
    let added = 0;
    for (const tab of snapshot.tabs) {
      for (const track of tab.tracks) {
        if (track.status !== "Done" || countedDone.current.has(track.id)) continue;
        countedDone.current.add(track.id);
        added += 1;
      }
    }
    if (!added) return;
    const previous = Number(window.localStorage.getItem("hrvatko_total_downloads") || "0") || 0;
    const next = previous + added;
    window.localStorage.setItem("hrvatko_total_downloads", String(next));
    window.localStorage.setItem("hrvatko_counted_download_ids", JSON.stringify([...countedDone.current].slice(-2000)));
    if (next > 0 && next % 25 === 0) {
      const timer = window.setTimeout(() => setDonateToast({ count: next }), 0);
      return () => window.clearTimeout(timer);
    }
  }, [snapshot]);

  useEffect(() => {
    if (!donateToast) return;
    const timer = window.setTimeout(() => setDonateToast(null), 12000);
    return () => window.clearTimeout(timer);
  }, [donateToast]);

  useEffect(() => {
    if (!donateOpen && !picker) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      if (picker) setPicker(null);
      else setDonateOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [donateOpen, picker]);

  function switchMode(next: Mode) {
    setMode(next);
    setActiveId(MODE_SINGLES[next]);
    setSelected([]);
    setMessage("");
    setError("");
  }

  function changeLang(next: Lang) {
    setLang(next);
    setInstrLang(next);
    window.localStorage.setItem("hrvatko-lang", next);
  }

  async function requestClose(tab: Tab) {
    if (tab.kind === "singles") return;
    if (tabNeedsCloseConfirm(tab.tracks) || tab.running) {
      setDeleteFiles(false);
      setCloseTab(tab);
      return;
    }
    await post("/api/queue/close", { tabId: tab.id, deleteFiles: false });
  }

  const summaryTracks = active?.tracks ?? [];
  const done = summaryTracks.filter((track) => track.status === "Done").length;
  const failed = summaryTracks.filter((track) => track.status === "Failed").length;
  const completedDownloads = summaryTracks.filter((track) => track.status === "Done" && track.downloadUrl);
  const progress =
    summaryTracks.length === 0
      ? 0
      : Math.round(summaryTracks.reduce((sum, track) => sum + (track.status === "Done" ? 100 : track.progress), 0) / summaryTracks.length);
  const sizeInfo = queueSize(summaryTracks, mode === "music" ? snapshot?.format ?? "mp3" : snapshot?.videoQuality ?? "best");
  const sizeLabel = t(lang, sizeInfo.exact && summaryTracks.length ? "exact_size" : "est_size", { size: formatSize(sizeInfo.bytes) });
  const compareTracks = (left: Track, right: Track) => {
    if (!sortKey) return 0;
    let cmp = 0;
    if (sortKey === "title") cmp = left.title.localeCompare(right.title);
    else if (sortKey === "progress") cmp = (left.status === "Done" ? 100 : left.progress) - (right.status === "Done" ? 100 : right.progress);
    else cmp = left.status.localeCompare(right.status);
    return sortDesc ? -cmp : cmp;
  };
  const visibleTracks = (() => {
    const rows = [...summaryTracks];
    if (!activeFirst) return rows.sort(compareTracks);
    const activeRows = rows.filter((track) => ACTIVE_STATUSES.has(track.status)).sort(compareTracks);
    const rest = rows.filter((track) => !ACTIVE_STATUSES.has(track.status)).sort(compareTracks);
    return [...activeRows, ...rest];
  })();
  const sessionLimit = limitState ?? snapshot?.downloadLimit ?? null;
  const limitActive = Boolean(sessionLimit && sessionLimit.maxDownloadsPerSession > 0);
  const remainingDownloads = sessionLimit?.remainingDownloads;
  const limitReached = Boolean(limitActive && remainingDownloads === 0);

  function toggleSort(next: SortKey) {
    if (sortKey === next) setSortDesc((current) => !current);
    else {
      setSortKey(next);
      setSortDesc(false);
    }
  }

  function sortMark(key: SortKey) {
    if (sortKey !== key) return "";
    return sortDesc ? " ▼" : " ▲";
  }

  return (
    <div className={`relative mx-auto flex w-full max-w-6xl flex-1 flex-col gap-4 px-4 py-6 md:px-6 ${donateToast ? "pb-40" : ""}`}>
      <header className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          <img src={withBase("/icon.png")} alt="" className="h-12 w-12 rounded-xl" />
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Hrvatko MP3 Downloader</h1>
            <p className="text-sm text-muted-foreground">{t(lang, "subtitle")}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => { setSettingsTab("youtube"); setSettingsOpen(true); }}>
            {snapshot?.signedIn ? t(lang, "youtube_in") : t(lang, "youtube_out")}
          </Button>
          <Button variant="outline" onClick={() => { setSettingsTab("general"); setSettingsOpen(true); }}>
            {t(lang, "settings")}
          </Button>
          <a href={site?.exeUrl || EXE_URL}>
            <Button>{t(lang, "download_desktop")}</Button>
          </a>
          <Button
            variant="outline"
            onClick={() => {
              setCopied("");
              setDonateOpen(true);
              fetch(withBase("/api/site-config"), { credentials: "same-origin" })
                .then((response) => response.json())
                .then((data: SiteDonation) => setSite(data))
                .catch(() => undefined);
            }}
          >
            {t(lang, "donate")}
          </Button>
        </div>
      </header>

      {limitActive && sessionLimit ? (
        <div className="rounded-xl border border-amber-500/30 bg-amber-950/30 px-4 py-3 text-sm text-amber-50">
          <p className="font-medium">{t(lang, "limit_banner_title")}</p>
          <p className="mt-1 text-amber-100/90">
            {limitReached
              ? t(lang, "limit_reached", { limit: sessionLimit.maxDownloadsPerSession })
              : t(lang, "limit_banner_body", {
                  limit: sessionLimit.maxDownloadsPerSession,
                  remaining: sessionLimit.remainingDownloads ?? 0,
                })}
          </p>
          <p className="mt-1 text-amber-100/80">{t(lang, "limit_banner_thanks")}</p>
          <Button
            className="mt-3"
            variant="outline"
            onClick={() => {
              setCopied("");
              setDonateOpen(true);
              fetch(withBase("/api/site-config"), { credentials: "same-origin" })
                .then((response) => response.json())
                .then((data: SiteDonation) => setSite(data))
                .catch(() => undefined);
            }}
          >
            {t(lang, "limit_donate")}
          </Button>
        </div>
      ) : null}

      {snapshot && !snapshot.binaries.ok ? (
        <div className="rounded-lg border border-red-500/40 bg-red-950/40 px-4 py-3 text-sm text-red-100">
          {snapshot.binaries.message}
        </div>
      ) : null}

      <div className="flex flex-wrap gap-2">
        {(["music", "video", "anywhere"] as Mode[]).map((item) => (
          <Button key={item} variant={mode === item ? "default" : "outline"} onClick={() => switchMode(item)}>
            {t(lang, item === "music" ? "mode_music" : item === "video" ? "mode_video" : "mode_anywhere")}
          </Button>
        ))}
      </div>

      <Card>
        <CardContent className="flex flex-col gap-4 pt-4">
          <Label>{t(lang, mode === "video" ? "paste_video" : mode === "anywhere" ? "paste_anywhere" : "paste")}</Label>
          <Textarea
            value={urls}
            onChange={(event) => setUrls(event.target.value)}
            placeholder={
              mode === "anywhere"
                ? "https://example.com/watch/video\nhttps://example.com/page-with-embeds"
                : "https://www.youtube.com/watch?v=...\nhttps://www.youtube.com/playlist?list=..."
            }
            className="min-h-28"
          />
          <div className="flex flex-wrap items-center gap-3">
            <Button
              disabled={busy || adding || searching}
              onClick={async () => {
                if (mode === "anywhere") {
                  setSearching(true);
                  setError("");
                  try {
                    const response = await fetch(withBase("/api/discover"), {
                      method: "POST",
                      credentials: "same-origin",
                      headers: { "Content-Type": "application/json" },
                      body: JSON.stringify({ urls }),
                    });
                    const data = (await response.json()) as {
                      videos?: DiscoveredVideo[];
                      errors?: string[];
                      error?: string;
                      snapshot?: Snapshot;
                    };
                    if (!response.ok) throw new Error(data.error || "Could not search for videos.");
                    if (data.snapshot) setSnapshot(data.snapshot);
                    const videos = data.videos ?? [];
                    if (!videos.length) {
                      setError(t(lang, "no_videos_found"));
                      return;
                    }
                    if (videos.length === 1) {
                      const next = await post("/api/queue", {
                        videos,
                        videoQuality: snapshot?.videoQuality ?? "best",
                      });
                      if (next) {
                        setUrls("");
                        setMessage(`${videos.length}`);
                      }
                      return;
                    }
                    setPicked(videos.map((video) => video.url));
                    setPicker(videos);
                  } catch (err) {
                    setError(err instanceof Error ? err.message : t(lang, "no_videos_found"));
                  } finally {
                    setSearching(false);
                  }
                  return;
                }
                setAdding(true);
                setAddingCount(0);
                try {
                  const next = await post("/api/queue", {
                    urls,
                    mode,
                    format: snapshot?.format ?? "mp3",
                    videoQuality: snapshot?.videoQuality ?? "best",
                    useArchive: snapshot?.useArchive ?? false,
                  });
                  if (next) {
                    const total = next.tabs.filter((tab) => tab.mode === mode).reduce((sum, tab) => sum + tab.tracks.length, 0);
                    setAddingCount(total);
                    setUrls("");
                    const playlist = next.tabs.find((tab) => tab.mode === mode && tab.kind === "playlist");
                    if (playlist) setActiveId(playlist.id);
                    setMessage(`${total}`);
                    await new Promise((resolve) => window.setTimeout(resolve, 450));
                  }
                } finally {
                  setAdding(false);
                  setAddingCount(0);
                }
              }}
            >
              {mode === "anywhere" ? t(lang, "find_videos") : t(lang, "add")}
            </Button>
            <span className="text-sm text-muted-foreground">{message}</span>
          </div>
          <div className="flex flex-wrap items-center gap-4">
            {mode === "music" ? (
              <>
                <Label>{t(lang, "format")}</Label>
                <select
                  className="rounded-md border border-border bg-background px-2 py-1 text-sm"
                  value={snapshot?.format ?? "mp3"}
                  onChange={(event) => void post("/api/queue", { format: event.target.value })}
                >
                  <option value="mp3">{t(lang, "format_mp3")}</option>
                  <option value="original">{t(lang, "format_original")}</option>
                  <option value="flac">{t(lang, "format_flac")}</option>
                </select>
              </>
            ) : (
              <>
                <Label>{t(lang, "video_quality")}</Label>
                <select
                  className="rounded-md border border-border bg-background px-2 py-1 text-sm"
                  value={snapshot?.videoQuality ?? "best"}
                  onChange={(event) => void post("/api/queue", { videoQuality: event.target.value })}
                >
                  {VIDEO_QUALITIES.map((quality) => (
                    <option key={quality} value={quality}>
                      {t(lang, `quality_${quality}`)}
                    </option>
                  ))}
                </select>
              </>
            )}
            <label className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={snapshot?.useArchive ?? false}
                onCheckedChange={(checked) => void post("/api/queue", { useArchive: checked === true })}
              />
              {mode === "music" ? t(lang, "archive") : t(lang, "archive_video")}
            </label>
            <Button variant="outline" disabled={busy} onClick={() => void fetch(withBase("/api/ytdlp/update"), { method: "POST", credentials: "same-origin" }).then(() => refresh())}>
              {t(lang, "update")}
            </Button>
          </div>
        </CardContent>
      </Card>

      <div className="flex flex-wrap gap-2">
        {modeTabs.map((tab) => (
          <div
            key={tab.id}
            className={`group flex h-9 min-w-28 items-center rounded-md border px-2 text-sm ${tabClass(tab.state, tab.id === active?.id)}`}
          >
            <button type="button" className="truncate px-1" onClick={() => setActiveId(tab.id)}>
              {tabTitle(tab.kind, tab.name, tab.tracks, t(lang, "singles"))}
            </button>
            {tab.kind === "playlist" ? (
              <button
                type="button"
                aria-label="Close"
                className="ml-1 inline-flex h-5 w-5 items-center justify-center opacity-0 group-hover:opacity-100"
                onClick={() => void requestClose(tab)}
              >
                ×
              </button>
            ) : (
              <span className="ml-1 inline-flex h-5 w-5" />
            )}
          </div>
        ))}
      </div>

      {active ? (
        <>
          <div className="flex flex-wrap gap-2">
            <Button
              disabled={busy || active.running || active.tracks.length === 0 || limitReached}
              onClick={() => {
                void refreshLimit(false).then(() => post("/api/queue/start", { tabId: active.id }));
              }}
            >
              {t(lang, "start")}
            </Button>
            <Button variant="outline" disabled={!active.running || busy} onClick={() => void post("/api/queue/pause", { tabId: active.id })}>
              {active.paused ? t(lang, "resume") : t(lang, "pause")}
            </Button>
            <Button variant="destructive" disabled={!active.running || busy} onClick={() => void post("/api/queue/stop", { tabId: active.id })}>
              {t(lang, "stop")}
            </Button>
            <Button variant="outline" disabled={active.running || busy} onClick={() => void post("/api/queue/retry", { tabId: active.id })}>
              {t(lang, "retry")}
            </Button>
            <Button variant="outline" disabled={active.running || busy} onClick={() => void post("/api/queue/clear", { tabId: active.id })}>
              {t(lang, "clear")}
            </Button>
            <Button
              variant="outline"
              disabled={busy || failed === 0}
              onClick={() => void post("/api/queue/clear-failed", { tabId: active.id })}
            >
              {t(lang, "clear_failed")}
            </Button>
            <Button
              variant="outline"
              disabled={busy || selected.length === 0}
              onClick={() => void post("/api/queue/remove", { tabId: active.id, trackIds: selected }).then(() => { setSelected([]); setMessage(""); })}
            >
              {t(lang, "remove_selected")}
            </Button>
            <label className="flex items-center gap-2 text-sm" title={t(lang, "active_first_tip")}>
              <Checkbox
                checked={activeFirst}
                onCheckedChange={(checked) => {
                  const next = checked === true;
                  setActiveFirst(next);
                  window.localStorage.setItem("hrvatko-active-first", next ? "1" : "0");
                }}
              />
              {t(lang, "active_first")}
            </label>
          </div>
          <div className="flex items-center justify-between text-sm text-muted-foreground">
            <span>
              {done} / {summaryTracks.length} · {failed} · {sizeLabel}
            </span>
            <span>{progress}%</span>
          </div>
          <Progress value={progress} />
          {completedDownloads.length >= 2 ? (
            <div>
              <Button onClick={() => setDownloadAllOpen(true)}>{t(lang, "download_all")}</Button>
            </div>
          ) : null}
          <div className="overflow-x-auto rounded-xl ring-1 ring-foreground/10">
            <table className="w-full min-w-0 text-left text-sm md:min-w-[760px]">
              <thead className="bg-muted/40 text-muted-foreground">
                <tr>
                  <th className="px-3 py-2"></th>
                  <th className="px-3 py-2">#</th>
                  <th className="px-3 py-2">
                    <button type="button" className="font-medium" onClick={() => toggleSort("title")}>
                      {t(lang, "col_title")}{sortMark("title")}
                    </button>
                  </th>
                  <th className="hidden px-3 py-2 md:table-cell">{t(lang, "col_quality")}</th>
                  <th className="hidden px-3 py-2 sm:table-cell">
                    <button type="button" className="font-medium" onClick={() => toggleSort("progress")}>
                      {t(lang, "col_progress")}{sortMark("progress")}
                    </button>
                  </th>
                  <th className="px-3 py-2">
                    <button type="button" className="font-medium" onClick={() => toggleSort("status")}>
                      {t(lang, "col_status")}{sortMark("status")}
                    </button>
                  </th>
                  <th className="hidden px-3 py-2 lg:table-cell">{t(lang, "col_error")}</th>
                  <th className="hidden px-3 py-2 sm:table-cell">{t(lang, "download_btn")}</th>
                  <th className="px-3 py-2">{t(lang, "col_remove")}</th>
                </tr>
              </thead>
              <tbody>
                {!snapshot ? (
                  <tr><td className="px-3 py-6 text-muted-foreground" colSpan={9}>{t(lang, "loading")}</td></tr>
                ) : active.tracks.length === 0 ? (
                  <tr><td className="px-3 py-6 text-muted-foreground" colSpan={9}>{t(lang, mode === "video" ? "empty_video" : mode === "anywhere" ? "empty_anywhere" : "empty")}</td></tr>
                ) : (
                  visibleTracks.map((track, index) => (
                    <tr key={track.id} className="border-t border-border/60">
                      <td className="px-3 py-2">
                        <Checkbox
                          checked={selected.includes(track.id)}
                          onCheckedChange={(checked) =>
                            setSelected((current) =>
                              checked === true ? [...current, track.id] : current.filter((id) => id !== track.id),
                            )
                          }
                        />
                      </td>
                      <td className="px-3 py-2">{index + 1}</td>
                      <td className="px-3 py-2">
                        <div className="font-medium">{track.title}</div>
                        {track.downloadUrl ? (
                          <a
                            className="mt-2 inline-flex h-8 items-center rounded-md bg-sky-600 px-3 text-xs font-semibold text-white sm:hidden"
                            href={track.downloadUrl}
                          >
                            {t(lang, "download_btn")}
                          </a>
                        ) : null}
                      </td>
                      <td className="hidden px-3 py-2 md:table-cell">{track.quality}</td>
                      <td className="hidden px-3 py-2 sm:table-cell"><Progress value={track.progress} /></td>
                      <td className={`px-3 py-2 ${STATUS_CLASS[track.failLabel || track.status] ?? ""}`}>
                        <Badge variant="outline">{t(lang, STATUS_KEY[track.failLabel || track.status] || "") || track.failLabel || track.status}</Badge>
                      </td>
                      <td className="hidden max-w-56 truncate px-3 py-2 text-xs text-muted-foreground lg:table-cell" title={track.error}>{track.error}</td>
                      <td className="hidden px-3 py-2 sm:table-cell">
                        {track.downloadUrl ? (
                          <a
                            className="inline-flex h-8 items-center rounded-md bg-sky-600 px-3 text-xs font-semibold text-white"
                            href={track.downloadUrl}
                          >
                            {t(lang, "download_btn")}
                          </a>
                        ) : (
                          <span className="text-xs text-muted-foreground">—</span>
                        )}
                      </td>
                      <td className="px-3 py-2">
                        <button
                          type="button"
                          aria-label={t(lang, "remove")}
                          className="inline-flex h-7 w-7 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground"
                          onClick={() => void post("/api/queue/remove", { tabId: active.id, trackIds: [track.id] }).then(() => setMessage(""))}
                        >
                          ×
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </>
      ) : null}

      {error ? <p className="text-sm text-red-400">{error}</p> : null}

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>{t(lang, "log")}</CardTitle>
          <Button variant="ghost" size="sm" onClick={() => setLogOpen((open) => !open)}>
            {logOpen ? t(lang, "hide_log") : t(lang, "show_log")}
          </Button>
        </CardHeader>
        {logOpen ? (
          <CardContent>
            <pre ref={logRef} className="max-h-56 overflow-auto rounded-lg bg-black/30 p-3 text-xs whitespace-pre-wrap text-muted-foreground">
              {logText || "yt-dlp"}
            </pre>
          </CardContent>
        ) : null}
      </Card>

      {settingsOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <div className="max-h-[90vh] w-full max-w-2xl overflow-auto rounded-xl bg-zinc-950 p-4 ring-1 ring-zinc-700">
            <div className="mb-3 flex gap-2">
              <Button variant={settingsTab === "general" ? "default" : "outline"} onClick={() => setSettingsTab("general")}>{t(lang, "general")}</Button>
              <Button variant={settingsTab === "youtube" ? "default" : "outline"} onClick={() => setSettingsTab("youtube")}>{t(lang, "youtube")}</Button>
              <Button variant={settingsTab === "instructions" ? "default" : "outline"} onClick={() => setSettingsTab("instructions")}>{t(lang, "instructions")}</Button>
            </div>
            {settingsTab === "general" ? (
              <div className="flex flex-col gap-3">
                <Label>{t(lang, "language")}</Label>
                <select className="rounded-md border border-border bg-background px-2 py-1" value={lang} onChange={(event) => changeLang(event.target.value === "hr" ? "hr" : "en")}>
                  <option value="en">English</option>
                  <option value="hr">Hrvatski</option>
                </select>
                <Label>{t(lang, "concurrent")}</Label>
                <input
                  type="number"
                  min={1}
                  max={4}
                  className="w-24 rounded-md border border-border bg-background px-2 py-1"
                  value={snapshot?.concurrency ?? 2}
                  onChange={(event) => void post("/api/queue", { concurrency: Number(event.target.value) })}
                />
                <p className="text-sm">
                  {t(lang, "contact")}:{" "}
                  <a className="text-sky-400 underline" href={`mailto:${site?.email || DONATION.email}`}>{site?.email || DONATION.email}</a>
                </p>
              </div>
            ) : null}
            {settingsTab === "youtube" ? (
              <div className="flex flex-col gap-3">
                <p className="text-sm text-muted-foreground">{t(lang, "web_auth")}</p>
                <input ref={fileRef} type="file" accept=".txt,text/plain" className="text-sm" />
                <div className="flex flex-wrap gap-2">
                  <Button
                    onClick={async () => {
                      const file = fileRef.current?.files?.[0];
                      if (!file) return;
                      const form = new FormData();
                      form.set("file", file);
                      setBusy(true);
                      try {
                        const next = await readSnapshot(await fetch(withBase("/api/youtube/cookies"), { method: "POST", body: form, credentials: "same-origin" }));
                        setSnapshot(next);
                      } catch (err) {
                        setError(err instanceof Error ? err.message : "Upload failed.");
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    {t(lang, "upload")}
                  </Button>
                  <Button
                    variant="outline"
                    onClick={async () => {
                      const response = await fetch(withBase("/api/youtube/test"), { method: "POST", credentials: "same-origin" });
                      const data = (await response.json()) as { ok?: boolean; message?: string; error?: string };
                      setAuthMessage(data.message || data.error || "");
                    }}
                  >
                    {t(lang, "test")}
                  </Button>
                  <Button
                    variant="outline"
                    onClick={async () => {
                      const next = await readSnapshot(await fetch(withBase("/api/youtube/cookies"), { method: "DELETE", credentials: "same-origin" }));
                      setSnapshot(next);
                    }}
                  >
                    {t(lang, "clear_session")}
                  </Button>
                </div>
                {authMessage ? <p className="whitespace-pre-wrap text-xs text-muted-foreground">{authMessage}</p> : null}
              </div>
            ) : null}
            {settingsTab === "instructions" ? (
              <div className="flex flex-col gap-3">
                <div className="flex gap-2">
                  <Button variant="outline" onClick={() => setInstrLang("en")}>English</Button>
                  <Button variant="outline" onClick={() => setInstrLang("hr")}>Hrvatski</Button>
                </div>
                <div className="prose prose-invert max-w-none text-sm" dangerouslySetInnerHTML={{ __html: t(instrLang, "instructions_html") }} />
              </div>
            ) : null}
            <div className="mt-4 flex justify-end">
              <Button variant="outline" onClick={() => setSettingsOpen(false)}>{t(lang, "cancel")}</Button>
            </div>
          </div>
        </div>
      ) : null}

      <footer className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
        <a className="text-sky-400 underline" href={site?.exeUrl || EXE_URL}>{t(lang, "download_desktop")}</a>
        <a className="underline" href={RELEASES_URL}>{t(lang, "releases_fallback")}</a>
        <a className="underline" href={`mailto:${site?.email || DONATION.email}`}>{site?.email || DONATION.email}</a>
        <a className="underline" href={withBase("/admin")}>{t(lang, "admin_link")}</a>
      </footer>

      {donateOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
          onClick={() => {
            setDonateOpen(false);
          }}
        >
          <div
            className="max-h-[90vh] w-full max-w-lg overflow-auto rounded-xl bg-zinc-950 p-4 ring-1 ring-zinc-700"
            onClick={(event) => event.stopPropagation()}
          >
            <h2 className="text-center text-xl font-semibold">{lang === "hr" ? site?.titleHr || t(lang, "donate_beer") : site?.titleEn || t(lang, "donate_beer")}</h2>
            <p className="mb-3 text-center text-sm text-muted-foreground">{lang === "hr" ? site?.messageHr || t(lang, "donate_sub") : site?.messageEn || t(lang, "donate_sub")}</p>
            <dl className="mt-3 flex flex-col gap-2 text-sm">
              {[
                [t(lang, "recipient"), site?.recipient || DONATION.recipient],
                [t(lang, "iban"), site?.iban || DONATION.iban],
                [t(lang, "model"), site?.model || DONATION.model],
                [t(lang, "amount"), `${site?.amount || DONATION.amount} EUR`],
                [t(lang, "description"), site?.description || DONATION.description],
              ].map(([label, value]) => (
                <div key={label} className="flex items-center justify-between gap-2">
                  <div>
                    <dt className="text-muted-foreground">{label}</dt>
                    <dd className="font-medium">{value}</dd>
                  </div>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={async () => {
                      await navigator.clipboard.writeText(value);
                      setCopied(value);
                    }}
                  >
                    {copied === value ? t(lang, "copied") : t(lang, "copy")}
                  </Button>
                </div>
              ))}
            </dl>
            <p className="mt-2 text-xs text-muted-foreground">{t(lang, "amount_note")}</p>
            {lang === "en" ? <p className="mt-2 text-xs text-muted-foreground">{t(lang, "donate_diacritics")}</p> : null}
            <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
              <span>{t(lang, "contact")}:</span>
              <a className="text-sky-400 underline" href={`mailto:${site?.email || DONATION.email}`}>{site?.email || DONATION.email}</a>
              <Button
                variant="outline"
                size="sm"
                onClick={async () => {
                  const email = site?.email || DONATION.email;
                  await navigator.clipboard.writeText(email);
                  setCopied(email);
                }}
              >
                {copied === (site?.email || DONATION.email) ? t(lang, "copied") : t(lang, "copy_email")}
              </Button>
            </div>
            <div className="mt-4 flex justify-end">
              <Button variant="outline" onClick={() => setDonateOpen(false)}>{t(lang, "close")}</Button>
            </div>
          </div>
        </div>
      ) : null}

      {picker ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <div className="max-h-[90vh] w-full max-w-3xl overflow-auto rounded-xl bg-zinc-950 p-4 ring-1 ring-zinc-700">
            <h2 className="text-lg font-semibold">{t(lang, "picker_title")}</h2>
            <p className="mb-3 text-sm text-muted-foreground">
              {t(lang, "picker_intro").replace("{count}", String(picker.length))}
            </p>
            <div className="mb-3 flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={picked.length === picker.length && picker.length > 0}
                  onCheckedChange={(checked) => setPicked(checked === true ? picker.map((video) => video.url) : [])}
                />
                {picked.length === picker.length ? t(lang, "picker_deselect_all") : t(lang, "picker_select_all")}
              </label>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setPicked(picked.length === picker.length ? [] : picker.map((video) => video.url))}
              >
                {picked.length === picker.length ? t(lang, "picker_deselect_all") : t(lang, "picker_select_all")}
              </Button>
              <span className="text-sm text-muted-foreground">
                {t(lang, "picker_selected", { selected: picked.length, total: picker.length })}
              </span>
            </div>
            <div className="overflow-x-auto rounded-lg ring-1 ring-zinc-700">
              <table className="w-full text-left text-sm">
                <thead className="bg-muted/40 text-muted-foreground">
                  <tr>
                    <th className="px-3 py-2">
                      <Checkbox
                        checked={picked.length === picker.length && picker.length > 0}
                        onCheckedChange={(checked) => setPicked(checked === true ? picker.map((video) => video.url) : [])}
                      />
                    </th>
                    <th className="px-3 py-2">{t(lang, "col_title")}</th>
                    <th className="px-3 py-2">{t(lang, "col_duration")}</th>
                    <th className="px-3 py-2">{t(lang, "col_resolution")}</th>
                    <th className="px-3 py-2">{t(lang, "col_source")}</th>
                  </tr>
                </thead>
                <tbody>
                  {picker.map((video) => (
                    <tr key={video.url} className="border-t border-border/60">
                      <td className="px-3 py-2">
                        <Checkbox
                          checked={picked.includes(video.url)}
                          onCheckedChange={(checked) =>
                            setPicked((current) =>
                              checked === true ? [...current, video.url] : current.filter((url) => url !== video.url),
                            )
                          }
                        />
                      </td>
                      <td className="px-3 py-2">
                        <div className="font-medium">{video.title}</div>
                        <div className="text-xs text-muted-foreground">{video.url}</div>
                      </td>
                      <td className="px-3 py-2">{video.duration}</td>
                      <td className="px-3 py-2">{video.resolution}</td>
                      <td className="px-3 py-2">{video.source}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-4 flex flex-wrap justify-end gap-2">
              <Button variant="outline" onClick={() => setPicker(null)}>{t(lang, "cancel")}</Button>
              <Button
                disabled={!picked.length}
                onClick={async () => {
                  const videos = picker.filter((video) => picked.includes(video.url));
                  setPicker(null);
                  const next = await post("/api/queue", {
                    videos,
                    videoQuality: snapshot?.videoQuality ?? "best",
                  });
                  if (next) {
                    setUrls("");
                    setActiveId(MODE_SINGLES.anywhere);
                    setMessage(`${videos.length}`);
                  }
                }}
              >
                {t(lang, "picker_download")}
              </Button>
            </div>
          </div>
        </div>
      ) : null}

      {downloadAllOpen && active ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <div className="w-full max-w-md rounded-xl bg-zinc-950 p-4 ring-1 ring-zinc-700">
            <p className="mb-4">{t(lang, "download_choice")}</p>
            <div className="flex flex-col gap-2">
              <Button
                onClick={() => {
                  setDownloadAllOpen(false);
                  window.location.href = withBase(`/api/files/zip?tabId=${encodeURIComponent(active.id)}`);
                }}
              >
                {t(lang, "download_zip")}
              </Button>
              <Button
                variant="outline"
                onClick={() => {
                  setDownloadAllOpen(false);
                  completedDownloads.forEach((track, index) => {
                    window.setTimeout(() => {
                      const link = document.createElement("a");
                      link.href = track.downloadUrl;
                      link.download = "";
                      document.body.appendChild(link);
                      link.click();
                      link.remove();
                    }, index * 350);
                  });
                }}
              >
                {t(lang, "download_individual")}
              </Button>
              <p className="text-xs text-muted-foreground">{t(lang, "download_multi_note")}</p>
              <Button variant="ghost" onClick={() => setDownloadAllOpen(false)}>{t(lang, "cancel")}</Button>
            </div>
          </div>
        </div>
      ) : null}

      {archivePrompt?.length ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <div className="w-full max-w-md rounded-xl bg-zinc-950 p-4 ring-1 ring-zinc-700">
            <p className="mb-3">
              {archivePrompt.length === 1
                ? t(lang, "archive_prompt")
                : t(lang, "archive_prompt_many", { count: archivePrompt.length })}
            </p>
            {archivePrompt.length > 1 ? (
              <ul className="mb-3 max-h-32 overflow-auto text-sm text-muted-foreground">
                {archivePrompt.map((track) => (
                  <li key={track.id} className="truncate">{track.title}</li>
                ))}
              </ul>
            ) : (
              <p className="mb-3 truncate text-sm text-muted-foreground">{archivePrompt[0]?.title}</p>
            )}
            <div className="flex justify-end gap-2">
              <Button
                variant="outline"
                onClick={() => {
                  for (const track of archivePrompt) dismissedArchive.current.add(track.id);
                  setArchivePrompt(null);
                }}
              >
                {t(lang, "archive_skip")}
              </Button>
              <Button
                onClick={() => {
                  const tracks = archivePrompt;
                  for (const track of tracks) dismissedArchive.current.add(track.id);
                  setArchivePrompt(null);
                  const tabId = snapshot?.tabs.find((tab) => tab.tracks.some((item) => item.id === tracks[0]?.id))?.id || activeId;
                  void post("/api/queue/redownload", { tabId, trackIds: tracks.map((track) => track.id) });
                }}
              >
                {t(lang, "archive_download_anyway")}
              </Button>
            </div>
          </div>
        </div>
      ) : null}

      {closeTab ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <div className="w-full max-w-md rounded-xl bg-zinc-950 p-4 ring-1 ring-zinc-700">
            <p className="mb-3">{t(lang, "close_cancel")}</p>
            <label className="mb-4 flex items-start gap-2 text-sm">
              <Checkbox checked={deleteFiles} onCheckedChange={(checked) => setDeleteFiles(checked === true)} />
              {t(lang, "close_delete")}
            </label>
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setCloseTab(null)}>{t(lang, "cancel")}</Button>
              <Button
                onClick={async () => {
                  const tabId = closeTab.id;
                  setCloseTab(null);
                  await post("/api/queue/close", { tabId, deleteFiles });
                  setActiveId(MODE_SINGLES[mode]);
                }}
              >
                {t(lang, "confirm")}
              </Button>
            </div>
          </div>
        </div>
      ) : null}

      {donateToast ? (
        <div className="pointer-events-none fixed bottom-4 right-4 z-40 w-[min(22rem,calc(100vw-2rem))]">
          <div className="pointer-events-auto rounded-xl bg-zinc-950 p-3 text-sm text-zinc-100 shadow-lg ring-1 ring-zinc-700">
            <div className="flex items-start gap-2">
              <p className="flex-1">{t(lang, "donate_toast", { count: donateToast.count })}</p>
              <button
                type="button"
                aria-label={t(lang, "donate_toast_dismiss")}
                className="inline-flex h-8 w-8 items-center justify-center rounded-md text-lg text-zinc-200 hover:bg-zinc-800 hover:text-white"
                onClick={() => setDonateToast(null)}
              >
                ×
              </button>
            </div>
            <Button
              className="mt-3"
              size="sm"
              onClick={() => {
                setDonateToast(null);
                setCopied("");
                setDonateOpen(true);
              }}
            >
              {t(lang, "donate_toast_donate")}
            </Button>
          </div>
        </div>
      ) : null}

      {adding || searching ? (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/60">
          <div className="rounded-xl bg-zinc-950/95 px-8 py-6 text-center ring-1 ring-zinc-700">
            <div className="mx-auto mb-3 h-8 w-8 animate-spin rounded-full border-2 border-zinc-600 border-t-sky-400" />
            <p className="font-semibold">{searching ? t(lang, "searching_videos") : t(lang, "checking_playlist")}</p>
            {addingCount ? (
              <p className="mt-1 text-sm text-muted-foreground">
                {t(lang, "adding_tracks").replace("{done}", String(addingCount)).replace("{total}", String(addingCount))}
              </p>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
