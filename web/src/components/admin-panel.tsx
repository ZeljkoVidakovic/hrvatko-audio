"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { withBase } from "@/lib/base-path";
import { formatSize } from "@/lib/sizes";
import { t, type Lang } from "@/lib/i18n";

type Config = {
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
  barcodeMode: "generated" | "custom";
};

type Stats = {
  activeUsers: number;
  totalVisits: number;
  uniqueVisitors: number;
  totalDownloads: number;
};

type HistoryRow = {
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

const EMPTY: Config = {
  titleEn: "",
  titleHr: "",
  messageEn: "",
  messageHr: "",
  recipient: "",
  iban: "",
  model: "",
  amount: "",
  description: "",
  email: "",
  exeUrl: "",
  barcodeMode: "generated",
};

export function AdminPanel() {
  const [lang, setLang] = useState<Lang>("en");
  const [configured, setConfigured] = useState<boolean | null>(null);
  const [signedIn, setSignedIn] = useState(false);
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [config, setConfig] = useState<Config>(EMPTY);
  const [barcode, setBarcode] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [limit, setLimit] = useState("0");
  const [stats, setStats] = useState<Stats | null>(null);
  const [history, setHistory] = useState<HistoryRow[]>([]);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [historyPage, setHistoryPage] = useState(1);
  const [historyQuery, setHistoryQuery] = useState("");
  const pageSize = 50;

  async function refreshSession() {
    const response = await fetch(withBase("/api/admin/session"), { credentials: "same-origin" });
    const data = (await response.json()) as { configured?: boolean; signedIn?: boolean };
    setConfigured(Boolean(data.configured));
    setSignedIn(Boolean(data.signedIn));
    return Boolean(data.signedIn);
  }

  async function loadConfig() {
    const response = await fetch(withBase("/api/admin/config"), { credentials: "same-origin" });
    const data = (await response.json()) as { config?: Config; preview?: { barcode?: string }; error?: string };
    if (!response.ok || !data.config) throw new Error(data.error || "Could not load settings.");
    setConfig(data.config);
    setBarcode(data.preview?.barcode || "");
  }

  async function loadSettings() {
    const response = await fetch(withBase("/api/admin/settings"), { credentials: "same-origin" });
    const data = (await response.json()) as { settings?: { maxDownloadsPerSession?: number }; error?: string };
    if (!response.ok || !data.settings) throw new Error(data.error || "Could not load download limit.");
    setLimit(String(data.settings.maxDownloadsPerSession ?? 0));
  }

  async function loadStats() {
    const response = await fetch(withBase("/api/admin/stats"), { credentials: "same-origin" });
    const data = (await response.json()) as Stats & { error?: string };
    if (!response.ok) throw new Error(data.error || "Could not load stats.");
    setStats(data);
  }

  async function loadHistory(page = historyPage, query = historyQuery) {
    const params = new URLSearchParams({ page: String(page), pageSize: String(pageSize), q: query });
    const response = await fetch(withBase(`/api/admin/downloads?${params.toString()}`), { credentials: "same-origin" });
    const data = (await response.json()) as { rows?: HistoryRow[]; total?: number; error?: string };
    if (!response.ok) throw new Error(data.error || "Could not load download history.");
    setHistory(data.rows || []);
    setHistoryTotal(data.total || 0);
    setHistoryPage(page);
  }

  async function loadAdminData() {
    await Promise.all([loadConfig(), loadSettings(), loadStats(), loadHistory(1, historyQuery)]);
  }

  useEffect(() => {
    const timer = window.setTimeout(() => {
      const saved = window.localStorage.getItem("hrvatko-lang");
      if (saved === "hr" || saved === "en") setLang(saved);
      refreshSession()
        .then((ok) => (ok ? loadAdminData() : undefined))
        .catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load admin."));
    }, 0);
    return () => window.clearTimeout(timer);
    // Initial admin session load.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!signedIn) return;
    const timer = window.setInterval(() => {
      void loadStats().catch(() => undefined);
    }, 8000);
    return () => window.clearInterval(timer);
  }, [signedIn]);

  function changeLang(next: Lang) {
    setLang(next);
    window.localStorage.setItem("hrvatko-lang", next);
  }

  function field(key: keyof Config, label: string) {
    return (
      <label className="flex flex-col gap-1 text-sm">
        <span>{label}</span>
        <Input value={config[key]} onChange={(event) => setConfig((current) => ({ ...current, [key]: event.target.value }))} />
      </label>
    );
  }

  const pages = Math.max(1, Math.ceil(historyTotal / pageSize));

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-4 px-4 py-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <h1 className="text-2xl font-semibold">{t(lang, "admin_title")}</h1>
        <div className="flex flex-wrap items-center gap-3">
          <Button variant={lang === "en" ? "default" : "outline"} onClick={() => changeLang("en")}>
            English
          </Button>
          <Button variant={lang === "hr" ? "default" : "outline"} onClick={() => changeLang("hr")}>
            Hrvatski
          </Button>
          <a className="text-sm text-sky-400 underline" href={withBase("/")}>{t(lang, "admin_back")}</a>
        </div>
      </div>

      {configured === false ? (
        <p className="rounded-lg border border-amber-500/40 bg-amber-950/40 px-4 py-3 text-sm text-amber-100">
          {t(lang, "admin_setup")}
        </p>
      ) : null}

      {configured && !signedIn ? (
        <form
          className="flex flex-col gap-3 rounded-xl bg-zinc-950 p-4 ring-1 ring-zinc-700"
          onSubmit={async (event) => {
            event.preventDefault();
            setError("");
            const response = await fetch(withBase("/api/admin/login"), {
              method: "POST",
              credentials: "same-origin",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ user, password }),
            });
            const data = (await response.json()) as { error?: string };
            if (!response.ok) {
              setError(data.error || t(lang, "admin_bad_login"));
              return;
            }
            setPassword("");
            setSignedIn(true);
            await loadAdminData();
          }}
        >
          <Label>{t(lang, "admin_user")}</Label>
          <Input value={user} onChange={(event) => setUser(event.target.value)} autoComplete="username" />
          <Label>{t(lang, "admin_password")}</Label>
          <Input type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" />
          <Button type="submit">{t(lang, "admin_login")}</Button>
        </form>
      ) : null}

      {signedIn ? (
        <>
          <section className="rounded-xl bg-zinc-950 p-4 ring-1 ring-zinc-700">
            <div className="mb-3 flex items-center justify-between gap-3">
              <h2 className="text-lg font-semibold">{t(lang, "admin_stats")}</h2>
              <Button type="button" variant="outline" onClick={() => void loadStats().catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not refresh stats."))}>
                {t(lang, "admin_refresh")}
              </Button>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {[
                [t(lang, "admin_active_users"), stats?.activeUsers ?? "—"],
                [t(lang, "admin_total_visits"), stats?.totalVisits ?? "—"],
                [t(lang, "admin_unique_visitors"), stats?.uniqueVisitors ?? "—"],
                [t(lang, "admin_total_downloads"), stats?.totalDownloads ?? "—"],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded-lg bg-zinc-900 px-4 py-3 ring-1 ring-zinc-800">
                  <p className="text-xs text-zinc-400">{label}</p>
                  <p className="mt-1 text-2xl font-semibold">{value}</p>
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-xl bg-zinc-950 p-4 ring-1 ring-zinc-700">
            <h2 className="text-lg font-semibold">{t(lang, "admin_limit")}</h2>
            <p className="mt-1 text-sm text-zinc-400">{t(lang, "admin_limit_help")}</p>
            <div className="mt-3 flex flex-wrap items-end gap-3">
              <label className="flex flex-col gap-1 text-sm">
                <span>{t(lang, "admin_limit")}</span>
                <Input value={limit} onChange={(event) => setLimit(event.target.value)} inputMode="numeric" min={0} max={200} />
              </label>
              <Button
                type="button"
                onClick={async () => {
                  setError("");
                  setMessage("");
                  const response = await fetch(withBase("/api/admin/settings"), {
                    method: "POST",
                    credentials: "same-origin",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ maxDownloadsPerSession: Number(limit) }),
                  });
                  const data = (await response.json()) as { settings?: { maxDownloadsPerSession?: number }; error?: string };
                  if (!response.ok || !data.settings) {
                    setError(data.error || "Could not save download limit.");
                    return;
                  }
                  setLimit(String(data.settings.maxDownloadsPerSession ?? 0));
                  setMessage(t(lang, "admin_limit_saved"));
                }}
              >
                {t(lang, "admin_limit_save")}
              </Button>
            </div>
          </section>

          <section className="rounded-xl bg-zinc-950 p-4 ring-1 ring-zinc-700">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-lg font-semibold">{t(lang, "admin_history")}</h2>
              <div className="flex flex-wrap gap-2">
                <Input
                  value={historyQuery}
                  placeholder={t(lang, "admin_history_search")}
                  onChange={(event) => setHistoryQuery(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") void loadHistory(1, historyQuery);
                  }}
                />
                <Button type="button" variant="outline" onClick={() => void loadHistory(1, historyQuery)}>
                  {t(lang, "admin_refresh")}
                </Button>
                <a href={withBase("/api/admin/downloads/csv")}>
                  <Button type="button">{t(lang, "admin_download_csv")}</Button>
                </a>
              </div>
            </div>
            <div className="overflow-x-auto rounded-lg ring-1 ring-zinc-800">
              <table className="w-full min-w-[860px] text-left text-sm">
                <thead className="bg-zinc-900 text-zinc-400">
                  <tr>
                    <th className="px-3 py-2">{t(lang, "admin_col_time")}</th>
                    <th className="px-3 py-2">{t(lang, "admin_col_title")}</th>
                    <th className="px-3 py-2">{t(lang, "admin_col_url")}</th>
                    <th className="px-3 py-2">{t(lang, "admin_col_format")}</th>
                    <th className="px-3 py-2">{t(lang, "admin_col_size")}</th>
                    <th className="px-3 py-2">{t(lang, "admin_col_session")}</th>
                  </tr>
                </thead>
                <tbody>
                  {history.length === 0 ? (
                    <tr>
                      <td className="px-3 py-6 text-zinc-400" colSpan={6}>{t(lang, "admin_history_empty")}</td>
                    </tr>
                  ) : (
                    history.map((row) => (
                      <tr key={row.id} className="border-t border-zinc-800">
                        <td className="px-3 py-2 whitespace-nowrap">{row.timestamp.replace("T", " ").replace("Z", " UTC")}</td>
                        <td className="px-3 py-2">{row.title}</td>
                        <td className="px-3 py-2">
                          <a className="text-sky-400 underline" href={row.url} target="_blank" rel="noopener noreferrer">
                            {row.url}
                          </a>
                        </td>
                        <td className="px-3 py-2">{row.mode} · {row.format}</td>
                        <td className="px-3 py-2">{row.sizeBytes ? formatSize(row.sizeBytes) : "—"}</td>
                        <td className="px-3 py-2 font-mono text-xs">{row.sessionId.slice(0, 8)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
            <div className="mt-3 flex items-center justify-between gap-3 text-sm">
              <Button type="button" variant="outline" disabled={historyPage <= 1} onClick={() => void loadHistory(historyPage - 1, historyQuery)}>
                {t(lang, "admin_prev")}
              </Button>
              <span>{t(lang, "admin_page", { page: historyPage, pages })}</span>
              <Button type="button" variant="outline" disabled={historyPage >= pages} onClick={() => void loadHistory(historyPage + 1, historyQuery)}>
                {t(lang, "admin_next")}
              </Button>
            </div>
          </section>

          <form
            className="flex flex-col gap-3"
            onSubmit={async (event) => {
              event.preventDefault();
              setError("");
              setMessage("");
              const response = await fetch(withBase("/api/admin/config"), {
                method: "PUT",
                credentials: "same-origin",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(config),
              });
              const data = (await response.json()) as { config?: Config; preview?: { barcode?: string }; error?: string };
              if (!response.ok || !data.config) {
                setError(data.error || "Could not save settings.");
                return;
              }
              setConfig(data.config);
              setBarcode(`${data.preview?.barcode || ""}&t=${Date.now()}`);
              setMessage(t(lang, "admin_saved"));
            }}
          >
            {field("titleEn", t(lang, "admin_title_en"))}
            {field("titleHr", t(lang, "admin_title_hr"))}
            {field("messageEn", t(lang, "admin_message_en"))}
            {field("messageHr", t(lang, "admin_message_hr"))}
            {field("recipient", t(lang, "recipient"))}
            {field("iban", t(lang, "iban"))}
            {field("model", t(lang, "model"))}
            {field("amount", t(lang, "amount"))}
            {field("description", t(lang, "description"))}
            {field("email", t(lang, "contact"))}
            {field("exeUrl", t(lang, "admin_exe"))}
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={config.barcodeMode === "generated"}
                onChange={(event) => setConfig((current) => ({ ...current, barcodeMode: event.target.checked ? "generated" : "custom" }))}
              />
              {t(lang, "admin_generate")}
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span>{t(lang, "admin_upload")}</span>
              <input
                type="file"
                accept=".png,.jpg,.jpeg,.svg,image/png,image/jpeg,image/svg+xml"
                onChange={async (event) => {
                  const file = event.target.files?.[0];
                  if (!file) return;
                  const form = new FormData();
                  form.set("file", file);
                  const response = await fetch(withBase("/api/admin/barcode"), { method: "POST", body: form, credentials: "same-origin" });
                  const data = (await response.json()) as { config?: Config; preview?: { barcode?: string }; error?: string };
                  if (!response.ok || !data.config) {
                    setError(data.error || "Upload failed.");
                    return;
                  }
                  setConfig(data.config);
                  setBarcode(`${data.preview?.barcode || ""}&t=${Date.now()}`);
                  setMessage(t(lang, "admin_saved"));
                }}
              />
            </label>
            {barcode ? (
              <div className="rounded-lg bg-white p-3">
                <img src={barcode} alt="HUB3A" className="mx-auto h-auto w-full" />
              </div>
            ) : null}
            <div className="flex flex-wrap gap-2">
              <Button type="submit">{t(lang, "admin_save")}</Button>
              <Button
                type="button"
                variant="outline"
                onClick={async () => {
                  const response = await fetch(withBase("/api/admin/config"), { method: "DELETE", credentials: "same-origin" });
                  const data = (await response.json()) as { config?: Config; preview?: { barcode?: string }; error?: string };
                  if (!response.ok || !data.config) {
                    setError(data.error || "Could not reset settings.");
                    return;
                  }
                  setConfig(data.config);
                  setBarcode(`${data.preview?.barcode || ""}&t=${Date.now()}`);
                  setMessage(t(lang, "admin_reset_done"));
                }}
              >
                {t(lang, "admin_reset")}
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={async () => {
                  await fetch(withBase("/api/admin/logout"), { method: "POST", credentials: "same-origin" });
                  setSignedIn(false);
                  setMessage("");
                }}
              >
                {t(lang, "admin_logout")}
              </Button>
            </div>
          </form>
        </>
      ) : null}

      {message ? <p className="text-sm text-emerald-400">{message}</p> : null}
      {error ? <p className="text-sm text-red-400">{error}</p> : null}
    </div>
  );
}
