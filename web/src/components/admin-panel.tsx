"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { withBase } from "@/lib/base-path";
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

  useEffect(() => {
    const saved = window.localStorage.getItem("hrvatko-lang");
    if (saved === "hr" || saved === "en") setLang(saved);
    refreshSession()
      .then((ok) => (ok ? loadConfig() : undefined))
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Could not load admin."));
  }, []);

  function field(key: keyof Config, label: string) {
    return (
      <label className="flex flex-col gap-1 text-sm">
        <span>{label}</span>
        <Input value={config[key]} onChange={(event) => setConfig((current) => ({ ...current, [key]: event.target.value }))} />
      </label>
    );
  }

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-4 px-4 py-8">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{t(lang, "admin_title")}</h1>
        <a className="text-sm text-sky-400 underline" href={withBase("/")}>{t(lang, "admin_back")}</a>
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
            await loadConfig();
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
      ) : null}

      {message ? <p className="text-sm text-emerald-400">{message}</p> : null}
      {error ? <p className="text-sm text-red-400">{error}</p> : null}
    </div>
  );
}
