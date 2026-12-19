import { connection } from "next/server";
import { adminConfigured, requestIsAdmin } from "@/lib/admin-auth";
import { adminStats } from "@/lib/runtime-store";

export async function GET(request: Request) {
  await connection();
  if (!adminConfigured()) {
    return Response.json({ error: "Admin login is not configured." }, { status: 503 });
  }
  if (!requestIsAdmin(request)) {
    return Response.json({ error: "Sign in as admin first." }, { status: 401 });
  }
  return Response.json(adminStats(), { headers: { "Cache-Control": "no-store" } });
}
