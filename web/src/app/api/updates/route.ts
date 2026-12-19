import { connection } from "next/server";
import { RELEASES_URL } from "@/lib/hub30";
import { publicSiteConfig } from "@/lib/site-config";
import { APP_VERSION, isNewer } from "@/lib/updates";

export async function GET() {
  await connection();
  try {
    const response = await fetch("https://api.github.com/repos/ZeljkoVidakovic/hrvatko-audio/releases/latest", {
      headers: { Accept: "application/vnd.github+json", "User-Agent": "HrvatkoMP3Downloader" },
      cache: "no-store",
    });
    if (!response.ok) {
      return Response.json({ ok: false, status: "error", message: `GitHub returned HTTP ${response.status}.` });
    }
    const payload = (await response.json()) as { tag_name?: string; html_url?: string };
    const tag = payload.tag_name || "";
    if (!tag) {
      return Response.json({ ok: false, status: "error", message: "The latest release has no version tag." });
    }
    const newer = isNewer(tag, APP_VERSION);
    return Response.json({
      ok: true,
      status: newer ? "update" : "current",
      latest: tag.replace(/^v/i, ""),
      current: APP_VERSION,
      exeUrl: publicSiteConfig().exeUrl,
      notesUrl: payload.html_url || RELEASES_URL,
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Could not reach GitHub.";
    return Response.json({ ok: false, status: "error", message });
  }
}
