import { connection } from "next/server";
import { snapshot } from "@/lib/jobs";
import { publicLimitState, touchSession } from "@/lib/runtime-store";
import { ensureSession, jsonWithSession } from "@/lib/session";

export async function GET(request: Request) {
  await connection();
  const session = ensureSession(request);
  const url = new URL(request.url);
  touchSession(session.sid, url.searchParams.get("visit") === "1");
  const snap = snapshot(session.sid);
  const active = snap.summary.active;
  return jsonWithSession(request, publicLimitState(session.sid, active));
}
