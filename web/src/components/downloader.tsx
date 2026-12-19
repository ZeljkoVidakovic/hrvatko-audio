"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";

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
  downloadUrl: string;
};

type Snapshot = {
  binaries: { ok: boolean; message: string; ytdlpVersion: string; ffmpegVersion: string };
  tracks: Track[];
  logs: string[];
  running: boolean;
  paused: boolean;
  format: "mp3" | "original" | "flac";
  browser: "none" | "chrome" | "edge" | "firefox";
  useArchive: boolean;
  summary: { done: number; failed: number; active: number; total: number; progress: number };
  error?: string;
};

const STATUS_CLASS: Record<string, string> = {
  Queued: "text-muted-foreground",
  Downloading: "text-sky-400",
  "Retrying (fallback)": "text-amber-400",
  Converting: "text-violet-300",
  Done: "text-emerald-400",
  Failed: "text-red-400",
};

async function readSnapshot(response: Response): Promise<Snapshot> {
  const data = (await response.json()) as Snapshot;
  if (!response.ok) throw new Error(data.error || "Request failed.");
  return data;
}

export function Downloader() {
  const [urls, setUrls] = useState("");
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [logOpen, setLogOpen] = useState(true);
  const logRef = useRef<HTMLPreElement>(null);

  async function refresh() {
    const next = await readSnapshot(await fetch("/api/queue"));
    setSnapshot(next);
    return next;
  }

  useEffect(() => {
    refresh().catch((err: unknown) => {
      setError(err instanceof Error ? err.message : "Could not load the queue.");
    });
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

  const summary = snapshot?.summary;
  const binariesMissing = snapshot && !snapshot.binaries.ok;
  const canStart = Boolean(snapshot && snapshot.tracks.length && !snapshot.running && !busy);

  const logText = useMemo(() => snapshot?.logs.join("\n") ?? "", [snapshot?.logs]);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [logText, logOpen]);

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-4 px-4 py-6 md:px-6">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">Hrvatko MP3 Downloader</h1>
        <p className="text-sm text-muted-foreground">
          Paste YouTube song or playlist URLs, queue every track, and download the highest available audio.
        </p>
      </header>

      {binariesMissing ? (
        <div className="rounded-lg border border-red-500/40 bg-red-950/40 px-4 py-3 text-sm text-red-100">
          {snapshot?.binaries.message} The published host needs yt-dlp and ffmpeg available to the server.
        </div>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Queue songs and playlists</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <Textarea
            value={urls}
            onChange={(event) => setUrls(event.target.value)}
            placeholder={"https://www.youtube.com/watch?v=...\nhttps://www.youtube.com/playlist?list=..."}
            className="min-h-28"
          />
          <div className="flex flex-wrap items-center gap-3">
            <Button
              disabled={busy || snapshot?.running}
              onClick={async () => {
                const next = await post("/api/queue", {
                  urls,
                  format: snapshot?.format ?? "mp3",
                  browser: snapshot?.browser ?? "none",
                  useArchive: snapshot?.useArchive ?? true,
                });
                if (next) {
                  setUrls("");
                  setMessage(`Queue now has ${next.summary.total} track(s).`);
                }
              }}
            >
              Add to Queue
            </Button>
            <span className="text-sm text-muted-foreground">{message}</span>
          </div>

          <div className="grid gap-3 md:grid-cols-3">
            <div className="flex flex-col gap-2">
              <Label>Format</Label>
              <Select
                value={snapshot?.format ?? "mp3"}
                onValueChange={(value) => {
                  if (value === "mp3" || value === "original" || value === "flac") {
                    void post("/api/queue", { format: value });
                  }
                }}
              >
                <SelectTrigger className="w-full">
                  <SelectValue>
                    {snapshot?.format === "flac"
                      ? "FLAC"
                      : snapshot?.format === "original"
                        ? "Original best audio (M4A/Opus)"
                        : "MP3 (320 kbps / best VBR)"}
                  </SelectValue>
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="mp3">MP3 (320 kbps / best VBR)</SelectItem>
                  <SelectItem value="original">Original best audio (M4A/Opus)</SelectItem>
                  <SelectItem value="flac">FLAC</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="flex flex-col gap-2">
              <Label>Browser cookies</Label>
              <Select
                value={snapshot?.browser ?? "none"}
                onValueChange={(value) => {
                  if (value === "none" || value === "chrome" || value === "edge" || value === "firefox") {
                    void post("/api/queue", { browser: value });
                  }
                }}
              >
                <SelectTrigger className="w-full">
                  <SelectValue>
                    {snapshot?.browser === "chrome"
                      ? "Chrome"
                      : snapshot?.browser === "edge"
                        ? "Edge"
                        : snapshot?.browser === "firefox"
                          ? "Firefox"
                          : "None"}
                  </SelectValue>
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">None</SelectItem>
                  <SelectItem value="chrome">Chrome</SelectItem>
                  <SelectItem value="edge">Edge</SelectItem>
                  <SelectItem value="firefox">Firefox</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="flex items-end gap-2 pb-1">
              <Checkbox
                checked={snapshot?.useArchive ?? true}
                onCheckedChange={(checked) => {
                  void post("/api/queue", { useArchive: checked === true });
                }}
              />
              <Label>Skip songs already in downloaded.txt</Label>
            </div>
          </div>
          <p className="text-xs text-muted-foreground">
            Browser cookies only work when this app is running on the same computer as that browser.
            Finished files are downloaded from the server to your device.
          </p>
        </CardContent>
      </Card>

      <div className="flex flex-wrap gap-2">
        <Button disabled={!canStart} onClick={() => void post("/api/queue/start")}>
          Start
        </Button>
        <Button
          variant="outline"
          disabled={!snapshot?.running || busy}
          onClick={() => void post("/api/queue/pause")}
        >
          {snapshot?.paused ? "Resume" : "Pause"}
        </Button>
        <Button
          variant="destructive"
          disabled={!snapshot?.running || busy}
          onClick={() => void post("/api/queue/stop")}
        >
          Stop
        </Button>
        <Button
          variant="outline"
          disabled={snapshot?.running || busy}
          onClick={() => void post("/api/queue/retry")}
        >
          Retry Failed
        </Button>
        <Button
          variant="outline"
          disabled={snapshot?.running || busy}
          onClick={() => void post("/api/queue/clear")}
        >
          Clear Completed
        </Button>
        <Button
          variant="outline"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            setError("");
            try {
              const response = await fetch("/api/ytdlp/update", { method: "POST" });
              const data = (await response.json()) as { output?: string; error?: string };
              if (!response.ok) throw new Error(data.error || "Update failed.");
              setMessage(data.output || "yt-dlp update finished.");
              await refresh();
            } catch (err) {
              setError(err instanceof Error ? err.message : "Update failed.");
            } finally {
              setBusy(false);
            }
          }}
        >
          Update yt-dlp
        </Button>
      </div>

      {error ? <p className="text-sm text-red-400">{error}</p> : null}

      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted-foreground">
          <span>
            Done {summary?.done ?? 0} / {summary?.total ?? 0} · Failed {summary?.failed ?? 0} · Active{" "}
            {summary?.active ?? 0}
          </span>
          <span>Overall {summary?.progress ?? 0}%</span>
        </div>
        <Progress value={summary?.progress ?? 0} />
      </div>

      <div className="overflow-x-auto rounded-xl ring-1 ring-foreground/10">
        <table className="w-full min-w-[760px] text-left text-sm">
          <thead className="bg-muted/40 text-muted-foreground">
            <tr>
              <th className="px-3 py-2 font-medium">#</th>
              <th className="px-3 py-2 font-medium">Title / URL</th>
              <th className="px-3 py-2 font-medium">Quality / Format</th>
              <th className="px-3 py-2 font-medium">Progress</th>
              <th className="px-3 py-2 font-medium">Speed / ETA</th>
              <th className="px-3 py-2 font-medium">Status</th>
              <th className="px-3 py-2 font-medium">Error</th>
            </tr>
          </thead>
          <tbody>
            {!snapshot ? (
              <tr>
                <td className="px-3 py-6 text-muted-foreground" colSpan={7}>
                  Loading queue…
                </td>
              </tr>
            ) : snapshot.tracks.length === 0 ? (
              <tr>
                <td className="px-3 py-6 text-muted-foreground" colSpan={7}>
                  No tracks yet. Paste a YouTube URL and add it to the queue.
                </td>
              </tr>
            ) : (
              snapshot.tracks.map((track, index) => (
                <tr key={track.id} className="border-t border-border/60">
                  <td className="px-3 py-2">{index + 1}</td>
                  <td className="px-3 py-2">
                    <div className="font-medium">{track.title}</div>
                    <div className="text-xs text-muted-foreground">
                      {track.playlistTitle || track.url}
                    </div>
                    {track.downloadUrl ? (
                      <a className="text-xs text-sky-400 underline" href={track.downloadUrl}>
                        Download file
                      </a>
                    ) : null}
                  </td>
                  <td className="px-3 py-2">{track.quality}</td>
                  <td className="px-3 py-2">
                    <div className="flex min-w-28 flex-col gap-1">
                      <Progress value={track.progress} />
                      <span className="text-xs text-muted-foreground">{Math.round(track.progress)}%</span>
                    </div>
                  </td>
                  <td className="px-3 py-2 text-xs text-muted-foreground">
                    {[track.speed, track.eta ? `ETA ${track.eta}` : ""].filter(Boolean).join(" · ")}
                  </td>
                  <td className={`px-3 py-2 ${STATUS_CLASS[track.status] ?? ""}`}>
                    <Badge variant="outline">{track.status}</Badge>
                  </td>
                  <td className="max-w-56 truncate px-3 py-2 text-xs text-muted-foreground" title={track.error}>
                    {track.error}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Live yt-dlp log</CardTitle>
          <Button variant="ghost" size="sm" onClick={() => setLogOpen((open) => !open)}>
            {logOpen ? "Hide live log" : "Show live log"}
          </Button>
        </CardHeader>
        {logOpen ? (
          <CardContent>
            <pre
              ref={logRef}
              className="max-h-56 overflow-auto rounded-lg bg-black/30 p-3 text-xs whitespace-pre-wrap text-muted-foreground"
            >
              {logText || "yt-dlp output will appear here."}
            </pre>
          </CardContent>
        ) : null}
      </Card>
    </div>
  );
}
