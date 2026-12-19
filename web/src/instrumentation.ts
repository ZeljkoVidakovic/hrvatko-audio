export async function register() {
  if (process.env.NEXT_RUNTIME === "nodejs") {
    const { startCleanupLoop } = await import("@/lib/cleanup");
    const { activeDownloadPaths } = await import("@/lib/jobs");
    startCleanupLoop(() => activeDownloadPaths());
  }
}
