import { existsSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import {
  adminConfigured,
  adminSessionValid,
  clearLoginFailures,
  credentialsMatch,
  loginBlocked,
  recordLoginFailure,
  signAdminSession,
} from "../src/lib/admin-auth";
import {
  DEFAULT_SITE_CONFIG,
  buildHub30Payload,
  loadSiteConfig,
  renderBarcode,
  resetSiteConfig,
  saveSiteConfig,
} from "../src/lib/site-config";

function assert(condition: unknown, message: string): asserts condition {
  if (!condition) throw new Error(message);
}

const dir = mkdtempSync(join(tmpdir(), "hrvatko-admin-"));
process.env.HRVATKO_SITE_CONFIG = join(dir, "site-config.json");

assert(!adminConfigured(), "admin should start unconfigured");
process.env.HRVATKO_ADMIN_USER = "owner";
process.env.HRVATKO_ADMIN_PASSWORD = "correct-horse";
process.env.HRVATKO_ADMIN_SECRET = "test-secret-value";
assert(adminConfigured(), "admin should be configured");
assert(credentialsMatch("owner", "correct-horse"), "valid credentials should match");
assert(!credentialsMatch("owner", "wrong"), "wrong password should fail");
assert(!credentialsMatch("other", "correct-horse"), "wrong user should fail");

const token = signAdminSession();
assert(adminSessionValid(token), "signed session should validate");
assert(!adminSessionValid(token + "x"), "tampered session should fail");
assert(!adminSessionValid(signAdminSession(Date.now() - 13 * 60 * 60 * 1000)), "expired session should fail");

clearLoginFailures("tester");
for (let i = 0; i < 5; i += 1) recordLoginFailure("tester");
assert(loginBlocked("tester"), "five failures should lock login");
clearLoginFailures("tester");
assert(!loginBlocked("tester"), "cleared failures should unlock login");

const defaults = loadSiteConfig();
assert(defaults.iban === DEFAULT_SITE_CONFIG.iban, "missing config should use defaults");
const saved = saveSiteConfig({
  titleEn: "Support the app",
  amount: "12.50",
  email: "owner@example.com",
});
const reloaded = loadSiteConfig();
assert(reloaded.titleEn === "Support the app", "saved title should reload");
assert(reloaded.amount === "12.50", "saved amount should reload");
assert(reloaded.email === "owner@example.com", "saved email should reload");
const payload = buildHub30Payload(saved);
assert(payload.includes("000000000001250\n"), "amount should become HUB cents");
assert(payload.startsWith("HRVHUB30\nEUR\n"), "payload header should stay HUB3A");
const image = await renderBarcode(saved).catch((error: unknown) => {
  throw error;
});
assert(image.type === "image/png" && image.body.subarray(0, 8).toString("hex") === "89504e470d0a1a0a", "generated barcode should be a PNG");
const pngPath = join(dir, "barcode.png");
writeFileSync(pngPath, image.body);
resetSiteConfig();
assert(loadSiteConfig().titleEn === DEFAULT_SITE_CONFIG.titleEn, "reset should restore defaults");
assert(!existsSync(process.env.HRVATKO_SITE_CONFIG || ""), "reset should remove the saved file");

console.log(JSON.stringify({ ok: true, pngPath, payload }));
