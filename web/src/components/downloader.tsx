"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { Textarea } from "@/components/ui/textarea";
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
};

type Tab = {
  id: string;
  kind: "singles" | "playlist";
  name: string;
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
  useArchive: boolean;
  concurrency: number;
  error?: string;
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
  const [urls, setUrls] = useState("");
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [activeId, setActiveId] = useState("singles");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [logOpen, setLogOpen] = useState(true);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState<"general" | "youtube" | "instructions">("general");
  const [instrLang, setInstrLang] = useState<Lang>("en");
  const [closeTab, setCloseTab] = useState<Tab | null>(null);
  const [deleteFiles, setDeleteFiles] = useState(false);
  const [authMessage, setAuthMessage] = useState("");
  const logRef = useRef<HTMLPreElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  async function refresh() {
    const next = await readSnapshot(await fetch("/api/queue", { credentials: "same-origin" }));
    setSnapshot(next);
    return next;
  }

  useEffect(() => {
    const saved = window.localStorage.getItem("hrvatko-lang");
    if (saved === "hr" || saved === "en") {
      setLang(saved);
      setInstrLang(saved);
    }
    refresh().catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load the queue."));
  }, []);

  useEffect(() => {
    if (!snapshot?.running) return;
    const timer = window.setInterval(() => {
      refresh().catch(() => undefined);
    }, 700);
    return () => window.clearInterval(timer);
  }, [snapshot?.running]);

  async function post(path: string, body?: unknown) {
    setBusy(true);
    setError("");
    try {
      const next = await readSnapshot(
        await fetch(path, {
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

  const active = snapshot?.tabs.find((tab) => tab.id === activeId) ?? snapshot?.tabs[0];
  const logText = useMemo(() => snapshot?.logs.join("\n") ?? "", [snapshot?.logs]);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [logText, logOpen]);

  useEffect(() => {
    if (snapshot && !snapshot.tabs.some((tab) => tab.id === activeId)) setActiveId("singles");
  }, [snapshot, activeId]);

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
  const progress =
    summaryTracks.length === 0
      ? 0
      : Math.round(summaryTracks.reduce((sum, track) => sum + (track.status === "Done" ? 100 : track.progress), 0) / summaryTracks.length);

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-4 px-4 py-6 md:px-6">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Hrvatko MP3 Downloader</h1>
          <p className="text-sm text-muted-foreground">{t(lang, "subtitle")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => { setSettingsTab("youtube"); setSettingsOpen(true); }}>
            {snapshot?.signedIn ? t(lang, "youtube_in") : t(lang, "youtube_out")}
          </Button>
          <Button variant="outline" onClick={() => { setSettingsTab("general"); setSettingsOpen(true); }}>
            {t(lang, "settings")}
          </Button>
        </div>
      </header>

      {snapshot && !snapshot.binaries.ok ? (
        <div className="rounded-lg border border-red-500/40 bg-red-950/40 px-4 py-3 text-sm text-red-100">
          {snapshot.binaries.message}
        </div>
      ) : null}

      <Card>
        <CardContent className="flex flex-col gap-4 pt-4">
          <Label>{t(lang, "paste")}</Label>
          <Textarea
            value={urls}
            onChange={(event) => setUrls(event.target.value)}
            placeholder={"https://www.youtube.com/watch?v=...\nhttps://www.youtube.com/playlist?list=..."}
            className="min-h-28"
          />
          <div className="flex flex-wrap items-center gap-3">
            <Button
              disabled={busy}
              onClick={async () => {
                const next = await post("/api/queue", {
                  urls,
                  format: snapshot?.format ?? "mp3",
                  useArchive: snapshot?.useArchive ?? true,
                });
                if (next) {
                  setUrls("");
                  const playlist = next.tabs.find((tab) => tab.kind === "playlist");
                  if (playlist) setActiveId(playlist.id);
                  setMessage(`${next.tabs.reduce((sum, tab) => sum + tab.tracks.length, 0)}`);
                }
              }}
            >
              {t(lang, "add")}
            </Button>
            <span className="text-sm text-muted-foreground">{message}</span>
          </div>
          <div className="flex flex-wrap items-center gap-4">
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
            <label className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={snapshot?.useArchive ?? true}
                onCheckedChange={(checked) => void post("/api/queue", { useArchive: checked === true })}
              />
              {t(lang, "archive")}
            </label>
            <Button variant="outline" disabled={busy} onClick={() => void fetch("/api/ytdlp/update", { method: "POST", credentials: "same-origin" }).then(() => refresh())}>
              {t(lang, "update")}
            </Button>
          </div>
        </CardContent>
      </Card>

      <div className="flex flex-wrap gap-2">
        {(snapshot?.tabs ?? []).map((tab) => (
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
            <Button disabled={busy || active.running || active.tracks.length === 0} onClick={() => void post("/api/queue/start", { tabId: active.id })}>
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
          </div>
          <div className="flex items-center justify-between text-sm text-muted-foreground">
            <span>
              {done} / {summaryTracks.length} · {failed}
            </span>
            <span>{progress}%</span>
          </div>
          <Progress value={progress} />
          <div className="overflow-x-auto rounded-xl ring-1 ring-foreground/10">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="bg-muted/40 text-muted-foreground">
                <tr>
                  <th className="px-3 py-2">#</th>
                  <th className="px-3 py-2">Title</th>
                  <th className="px-3 py-2">Quality</th>
                  <th className="px-3 py-2">Progress</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Error</th>
                </tr>
              </thead>
              <tbody>
                {!snapshot ? (
                  <tr><td className="px-3 py-6 text-muted-foreground" colSpan={6}>{t(lang, "loading")}</td></tr>
                ) : active.tracks.length === 0 ? (
                  <tr><td className="px-3 py-6 text-muted-foreground" colSpan={6}>{t(lang, "empty")}</td></tr>
                ) : (
                  active.tracks.map((track, index) => (
                    <tr key={track.id} className="border-t border-border/60">
                      <td className="px-3 py-2">{index + 1}</td>
                      <td className="px-3 py-2">
                        <div className="font-medium">{track.title}</div>
                        {track.downloadUrl ? <a className="text-xs text-sky-400 underline" href={track.downloadUrl}>Download file</a> : null}
                      </td>
                      <td className="px-3 py-2">{track.quality}</td>
                      <td className="px-3 py-2"><Progress value={track.progress} /></td>
                      <td className={`px-3 py-2 ${STATUS_CLASS[track.failLabel || track.status] ?? ""}`}>
                        <Badge variant="outline">{track.failLabel || track.status}</Badge>
                      </td>
                      <td className="max-w-56 truncate px-3 py-2 text-xs text-muted-foreground" title={track.error}>{track.error}</td>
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
                        const next = await readSnapshot(await fetch("/api/youtube/cookies", { method: "POST", body: form, credentials: "same-origin" }));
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
                      const response = await fetch("/api/youtube/test", { method: "POST", credentials: "same-origin" });
                      const data = (await response.json()) as { ok?: boolean; message?: string; error?: string };
                      setAuthMessage(data.message || data.error || "");
                    }}
                  >
                    {t(lang, "test")}
                  </Button>
                  <Button
                    variant="outline"
                    onClick={async () => {
                      const next = await readSnapshot(await fetch("/api/youtube/cookies", { method: "DELETE", credentials: "same-origin" }));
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
                  setActiveId("singles");
                }}
              >
                {t(lang, "confirm")}
              </Button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
