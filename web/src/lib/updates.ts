export const APP_VERSION = "0.3.3";

export function parseVersion(value: string): number[] {
  return (value || "")
    .trim()
    .replace(/^v/i, "")
    .split(".")
    .map((piece) => {
      const digits = piece.replace(/\D/g, "");
      return digits ? Number(digits) : 0;
    });
}

export function isNewer(latest: string, current = APP_VERSION): boolean {
  const left = parseVersion(latest);
  const right = parseVersion(current);
  const width = Math.max(left.length, right.length);
  for (let i = 0; i < width; i += 1) {
    const a = left[i] ?? 0;
    const b = right[i] ?? 0;
    if (a !== b) return a > b;
  }
  return false;
}
