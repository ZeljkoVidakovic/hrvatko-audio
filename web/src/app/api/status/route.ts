import { connection } from "next/server";
import { snapshot } from "@/lib/jobs";
import { ensureSession, jsonWithSession } from "@/lib/session";

export async function GET(request: Request) {
  await connection();
  const session = ensureSession(request);
  return jsonWithSession(request, snapshot(session.sid));
}
