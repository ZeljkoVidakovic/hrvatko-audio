import { spawn, type ChildProcess } from "node:child_process";

export const DEFAULT_STALL_TIMEOUT_MS = 180_000;

export function stallTimeoutMs(): number {
  const raw = Number(process.env.HRVATKO_STALL_TIMEOUT_SEC);
  if (Number.isFinite(raw) && raw > 0) return Math.max(50, Math.round(raw * 1000));
  return DEFAULT_STALL_TIMEOUT_MS;
}

export function utf8ChildEnv(base: NodeJS.ProcessEnv = process.env): NodeJS.ProcessEnv {
  return { ...base, PYTHONUTF8: "1", PYTHONIOENCODING: "utf-8" };
}

export function downloadSpawnOptions() {
  return {
    windowsHide: true,
    detached: process.platform !== "win32",
    stdio: ["ignore", "pipe", "pipe"] as ["ignore", "pipe", "pipe"],
    env: utf8ChildEnv(),
  };
}

export function killProcessTree(child: ChildProcess | null | undefined): void {
  if (!child) return;
  const pid = child.pid;
  if (!pid) {
    try {
      child.kill("SIGTERM");
    } catch {
      // Process already exited.
    }
    return;
  }
  if (process.platform === "win32") {
    spawn("taskkill", ["/T", "/F", "/PID", String(pid)], {
      windowsHide: true,
      stdio: "ignore",
    });
    return;
  }
  try {
    process.kill(-pid, "SIGTERM");
  } catch {
    try {
      child.kill("SIGTERM");
    } catch {
      // Process already exited.
    }
  }
  setTimeout(() => {
    try {
      process.kill(-pid, "SIGKILL");
    } catch {
      try {
        child.kill("SIGKILL");
      } catch {
        // Process already exited.
      }
    }
  }, 4000).unref?.();
}
