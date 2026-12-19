import { existsSync } from "node:fs";
import { dirname, join } from "node:path";

export function dataDir(): string {
  const configured = process.env.HRVATKO_DATA_DIR?.trim();
  if (configured) return configured;
  const nextDir = join(/* turbopackIgnore: true */ process.cwd(), ".data");
  const legacyDir = join(/* turbopackIgnore: true */ process.cwd(), "data");
  if (!existsSync(nextDir) && existsSync(join(legacyDir, "site-config.json"))) {
    return legacyDir;
  }
  return nextDir;
}

export function dataFile(...parts: string[]): string {
  return join(/* turbopackIgnore: true */ dataDir(), ...parts);
}

export function siteConfigPath(): string {
  const override = process.env.HRVATKO_SITE_CONFIG?.trim();
  if (override) return override;
  return dataFile("site-config.json");
}

export function siteConfigDir(): string {
  return dirname(siteConfigPath());
}
