import { connection } from "next/server";
import { adminConfigured, requestIsAdmin } from "@/lib/admin-auth";
import { downloadsCsv } from "@/lib/runtime-store";

export async function GET(request: Request) {
  await connection();
  if (!adminConfigured()) {
    return Response.json({ error: "Admin login is not configured." }, { status: 503 });
  }
  if (!requestIsAdmin(request)) {
    return Response.json({ error: "Sign in as admin first." }, { status: 401 });
  }
  const csv = downloadsCsv();
  return new Response(csv, {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": 'attachment; filename="hrvatko-downloads.csv"',
      "Cache-Control": "no-store",
    },
  });
}
