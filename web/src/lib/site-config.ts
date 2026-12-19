import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { extname, join } from "node:path";
import bwipjs from "bwip-js/node";
import { dataDir as runtimeDataDir, siteConfigDir, siteConfigPath } from "./data-dir";
import { DONATION, EXE_URL } from "./hub30";

export type SiteConfig = {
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
  barcodeFile: string;
};

export const DEFAULT_SITE_CONFIG: SiteConfig = {
  titleEn: "Da se nađe za pivo",
  titleHr: "Da se nađe za pivo",
  messageEn: "Buy me a beer / Support development",
  messageHr: "Časti me pivom / podrži razvoj",
  recipient: DONATION.recipient,
  iban: DONATION.iban,
  model: DONATION.model,
  amount: DONATION.amount,
  description: DONATION.description,
  email: DONATION.email,
  exeUrl: "",
  barcodeMode: "generated",
  barcodeFile: "",
};

const ALLOWED_BARCODE = new Set([".png", ".jpg", ".jpeg", ".svg"]);

export function configPath(): string {
  return siteConfigPath();
}

export function dataDir(): string {
  if (process.env.HRVATKO_SITE_CONFIG?.trim() && !process.env.HRVATKO_DATA_DIR?.trim()) {
    return siteConfigDir();
  }
  return runtimeDataDir();
}

export function amountToHub(amount: string): string {
  const normalized = amount.trim().replace(",", ".");
  if (!/^\d+(\.\d{1,2})?$/.test(normalized)) {
    throw new Error("Suggested amount must be a euro amount such as 10.00.");
  }
  const cents = Math.round(Number(normalized) * 100);
  if (!Number.isFinite(cents) || cents < 0 || cents > 999_999_999_999_999) {
    throw new Error("Suggested amount is out of range.");
  }
  return String(cents).padStart(15, "0");
}

export function buildHub30Payload(config: Pick<SiteConfig, "recipient" | "iban" | "model" | "amount" | "description">): string {
  const recipient = config.recipient.trim();
  const iban = config.iban.replace(/\s+/g, "").toUpperCase();
  const model = config.model.trim().toUpperCase();
  const description = config.description.trim();
  if (!recipient || recipient.length > 30) throw new Error("Recipient name must be 1 to 30 characters.");
  if (!/^HR\d{19}$/.test(iban)) throw new Error("IBAN must be a Croatian IBAN: HR followed by 19 digits.");
  if (!/^HR\d{2}$/.test(model)) throw new Error("Model must look like HR99.");
  if (!description || description.length > 35) throw new Error("Description must be 1 to 35 characters.");
  return [
    "HRVHUB30",
    "EUR",
    amountToHub(config.amount),
    "",
    "",
    "",
    recipient,
    "",
    "",
    iban,
    model,
    "",
    "",
    description,
    "",
  ].join("\n");
}

function cleanText(value: unknown, fallback: string, max: number): string {
  if (typeof value !== "string") return fallback;
  const text = value.replace(/\r/g, "").trim();
  if (!text) return fallback;
  if (text.length > max) throw new Error(`A field is longer than ${max} characters.`);
  return text;
}

export function normalizeConfig(input: Partial<SiteConfig>, current = DEFAULT_SITE_CONFIG): SiteConfig {
  const next: SiteConfig = {
    titleEn: cleanText(input.titleEn, current.titleEn, 80),
    titleHr: cleanText(input.titleHr, current.titleHr, 80),
    messageEn: cleanText(input.messageEn, current.messageEn, 160),
    messageHr: cleanText(input.messageHr, current.messageHr, 160),
    recipient: cleanText(input.recipient, current.recipient, 30),
    iban: cleanText(input.iban, current.iban, 34).replace(/\s+/g, "").toUpperCase(),
    model: cleanText(input.model, current.model, 4).toUpperCase(),
    amount: cleanText(input.amount, current.amount, 16),
    description: cleanText(input.description, current.description, 35),
    email: cleanText(input.email, current.email, 120),
    exeUrl: typeof input.exeUrl === "string" ? input.exeUrl.trim() : current.exeUrl,
    barcodeMode: input.barcodeMode === "custom" ? "custom" : "generated",
    barcodeFile: typeof input.barcodeFile === "string" ? input.barcodeFile : current.barcodeFile,
  };
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(next.email)) throw new Error("Contact email is not valid.");
  if (next.exeUrl && !/^https:\/\/[^\s]+$/i.test(next.exeUrl)) {
    throw new Error("The desktop download URL must start with https://.");
  }
  buildHub30Payload(next);
  if (next.barcodeMode === "custom" && !next.barcodeFile) {
    throw new Error("Upload a barcode image before choosing a custom barcode.");
  }
  return next;
}

export function loadSiteConfig(): SiteConfig {
  const path = configPath();
  if (!existsSync(path)) return { ...DEFAULT_SITE_CONFIG };
  try {
    const parsed = JSON.parse(readFileSync(path, "utf8")) as Partial<SiteConfig>;
    return normalizeConfig(parsed, DEFAULT_SITE_CONFIG);
  } catch {
    return { ...DEFAULT_SITE_CONFIG };
  }
}

export function saveSiteConfig(input: Partial<SiteConfig>): SiteConfig {
  const current = loadSiteConfig();
  const next = normalizeConfig({ ...current, ...input }, current);
  mkdirSync(dataDir(), { recursive: true });
  writeFileSync(configPath(), `${JSON.stringify(next, null, 2)}\n`, "utf8");
  return next;
}

export function resetSiteConfig(): SiteConfig {
  const path = configPath();
  if (existsSync(path)) rmSync(path, { force: true });
  const custom = join(dataDir(), "custom-barcode");
  for (const ext of ALLOWED_BARCODE) {
    const file = `${custom}${ext}`;
    if (existsSync(file)) rmSync(file, { force: true });
  }
  return { ...DEFAULT_SITE_CONFIG };
}

export function publicSiteConfig(config = loadSiteConfig()) {
  const payload = buildHub30Payload(config);
  return {
    titleEn: config.titleEn,
    titleHr: config.titleHr,
    messageEn: config.messageEn,
    messageHr: config.messageHr,
    recipient: config.recipient,
    iban: config.iban,
    model: config.model,
    amount: config.amount,
    description: config.description,
    email: config.email,
    exeUrl: config.exeUrl || EXE_URL,
    barcodeMode: config.barcodeMode,
    payload,
    barcode: `${process.env.NEXT_PUBLIC_BASE_PATH || ""}/api/barcode?v=${encodeURIComponent(payload.slice(0, 24))}-${config.barcodeMode}`,
  };
}

export async function renderBarcode(config = loadSiteConfig()): Promise<{ body: Buffer; type: string }> {
  if (config.barcodeMode === "custom" && config.barcodeFile) {
    const file = join(dataDir(), config.barcodeFile);
    if (existsSync(file)) {
      const ext = extname(file).toLowerCase();
      const type = ext === ".svg" ? "image/svg+xml" : ext === ".png" ? "image/png" : "image/jpeg";
      return { body: readFileSync(file), type };
    }
  }
  const png = await new Promise<Buffer>((resolve, reject) => {
    bwipjs.toBuffer(
      {
        bcid: "pdf417",
        text: buildHub30Payload(config),
        columns: 6,
        eclevel: 5,
        scale: 3,
        paddingwidth: 12,
        paddingheight: 12,
        backgroundcolor: "FFFFFF",
      } as Parameters<typeof bwipjs.toBuffer>[0],
      (error, buffer) => {
        if (error) reject(error);
        else resolve(buffer);
      },
    );
  });
  return { body: png, type: "image/png" };
}

export function saveCustomBarcode(filename: string, bytes: Buffer): SiteConfig {
  const ext = extname(filename).toLowerCase();
  if (!ALLOWED_BARCODE.has(ext)) throw new Error("Upload a PNG, JPG, or SVG barcode.");
  if (bytes.length < 32 || bytes.length > 1_500_000) throw new Error("The barcode image must be between 32 bytes and 1.5 MB.");
  if (ext === ".png" && bytes.subarray(0, 8).toString("hex") !== "89504e470d0a1a0a") {
    throw new Error("That file is not a PNG image.");
  }
  if ((ext === ".jpg" || ext === ".jpeg") && !(bytes[0] === 0xff && bytes[1] === 0xd8)) {
    throw new Error("That file is not a JPEG image.");
  }
  if (ext === ".svg") {
    const text = bytes.toString("utf8");
    if (!text.includes("<svg") || /<script/i.test(text)) throw new Error("Upload a plain SVG barcode without scripts.");
  }
  mkdirSync(dataDir(), { recursive: true });
  const stored = `custom-barcode${ext === ".jpeg" ? ".jpg" : ext}`;
  for (const old of ALLOWED_BARCODE) {
    const previous = join(dataDir(), `custom-barcode${old}`);
    if (existsSync(previous)) rmSync(previous, { force: true });
  }
  writeFileSync(join(dataDir(), stored), bytes);
  return saveSiteConfig({ barcodeMode: "custom", barcodeFile: stored });
}
