import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";

export const ADMIN_COOKIE = "hrvatko_admin";
const MAX_FAILURES = 5;
const LOCK_MS = 60_000;
const SESSION_MS = 12 * 60 * 60 * 1000;

type Attempt = { failures: number; lockedUntil: number };

const globalAttempts = globalThis as typeof globalThis & { __hrvatkoAdminAttempts?: Map<string, Attempt> };

function attempts(): Map<string, Attempt> {
  if (!globalAttempts.__hrvatkoAdminAttempts) globalAttempts.__hrvatkoAdminAttempts = new Map();
  return globalAttempts.__hrvatkoAdminAttempts;
}

export function adminConfigured(): boolean {
  return Boolean(process.env.HRVATKO_ADMIN_USER?.trim() && process.env.HRVATKO_ADMIN_PASSWORD && process.env.HRVATKO_ADMIN_SECRET?.trim());
}

function digest(value: string): Buffer {
  return createHmac("sha256", "hrvatko-admin-compare").update(value).digest();
}

export function safeEqual(left: string, right: string): boolean {
  return timingSafeEqual(digest(left), digest(right));
}

export function credentialsMatch(user: string, password: string): boolean {
  const expectedUser = process.env.HRVATKO_ADMIN_USER?.trim() || "";
  const expectedPassword = process.env.HRVATKO_ADMIN_PASSWORD || "";
  const userOk = safeEqual(user, expectedUser);
  const passwordOk = safeEqual(password, expectedPassword);
  return userOk && passwordOk;
}

export function clientKey(request: Request): string {
  return request.headers.get("x-forwarded-for")?.split(",")[0]?.trim() || "local";
}

export function loginBlocked(key: string, now = Date.now()): boolean {
  const current = attempts().get(key);
  return Boolean(current && current.lockedUntil > now);
}

export function recordLoginFailure(key: string, now = Date.now()): void {
  const current = attempts().get(key) || { failures: 0, lockedUntil: 0 };
  if (current.lockedUntil > now) return;
  current.failures += 1;
  if (current.failures >= MAX_FAILURES) {
    current.lockedUntil = now + LOCK_MS;
    current.failures = 0;
  }
  attempts().set(key, current);
}

export function clearLoginFailures(key: string): void {
  attempts().delete(key);
}

function secret(): string {
  return process.env.HRVATKO_ADMIN_SECRET?.trim() || "";
}

export function signAdminSession(now = Date.now()): string {
  const exp = String(now + SESSION_MS);
  const nonce = randomBytes(16).toString("hex");
  const body = `${exp}.${nonce}`;
  const mac = createHmac("sha256", secret()).update(body).digest("hex");
  return `${body}.${mac}`;
}

export function adminSessionValid(token: string | null, now = Date.now()): boolean {
  if (!token || !adminConfigured()) return false;
  const parts = token.split(".");
  if (parts.length !== 3) return false;
  const [exp, nonce, mac] = parts;
  if (!/^\d+$/.test(exp) || !/^[0-9a-f]+$/.test(nonce) || !/^[0-9a-f]+$/.test(mac)) return false;
  if (Number(exp) < now) return false;
  const expected = createHmac("sha256", secret()).update(`${exp}.${nonce}`).digest("hex");
  return safeEqual(mac, expected);
}

export function readAdminCookie(request: Request): string | null {
  const cookie = request.headers.get("cookie") || "";
  const match = cookie.match(/(?:^|;\s*)hrvatko_admin=([^;]+)/);
  return match?.[1] ? decodeURIComponent(match[1]) : null;
}

export function requestIsAdmin(request: Request): boolean {
  return adminSessionValid(readAdminCookie(request));
}

export function adminCookie(token: string, maxAge = Math.floor(SESSION_MS / 1000)): string {
  return `${ADMIN_COOKIE}=${encodeURIComponent(token)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${maxAge}`;
}

export function clearAdminCookie(): string {
  return `${ADMIN_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0`;
}
