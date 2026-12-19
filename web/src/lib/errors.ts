const PRIVATE_RE = /private video/i;
const UNAVAILABLE_RE =
  /video unavailable|this video is not available|this video has been removed|video has been removed|this video is unavailable/i;
const AUTH_RE =
  /sign in to confirm|confirm you.?re not a bot|confirm your age|age[- ]restricted|login required|please sign in|sign in to view|this video may be inappropriate|members[- ]only|join this channel|http error 403|403: forbidden/i;
const COOKIE_LOCK_RE =
  /could not copy|database is locked|failed to decrypt|app-bound|app bound|unable to decrypt|cookies database/i;

export function classifyError(message: string): "private" | "unavailable" | "auth" | "other" {
  if (PRIVATE_RE.test(message)) return "private";
  if (UNAVAILABLE_RE.test(message)) return "unavailable";
  if (AUTH_RE.test(message)) return "auth";
  return "other";
}

export function shortStatus(message: string): string {
  const kind = classifyError(message);
  if (kind === "private") return "Private video";
  if (kind === "unavailable") return "Unavailable";
  return "";
}

export function shouldRetry(message: string, signedIn: boolean): boolean {
  const kind = classifyError(message);
  if (kind === "private" || kind === "unavailable") return false;
  if (kind === "auth" && !signedIn) return false;
  return true;
}

export function chromeCookieProblem(message: string): boolean {
  return COOKIE_LOCK_RE.test(message);
}
