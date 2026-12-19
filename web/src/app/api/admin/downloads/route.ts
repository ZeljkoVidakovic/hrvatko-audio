import { connection } from "next/server";
import { adminConfigured, requestIsAdmin } from "@/lib/admin-auth";
import { listDownloadHistory } from "@/lib/runtime-store";

export async function GET(request: Request) {
  await connection();
  if (!adminConfigured()) {
    return Response.json({ error: "Admin login is not configured." }, { status: 503 });
  }
  if (!requestIsAdmin(request)) {
    return Response.json({ error: "Sign in as admin first." }, { status: 401 });
  }
  const url = new URL(request.url);
  const query = (url.searchParams.get("q") || "").trim().toLowerCase();
  const page = Math.max(1, Number(url.searchParams.get("page") || 1) || 1);
  const pageSize = Math.min(200, Math.max(10, Number(url.searchParams.get("pageSize") || 50) || 50));
  let rows = listDownloadHistory();
  if (query) {
    rows = rows.filter((row) =>
      [row.title, row.url, row.filename, row.mode, row.format, row.sessionId, row.status]
        .join(" ")
        .toLowerCase()
        .includes(query),
    );
  }
  const total = rows.length;
  const start = (page - 1) * pageSize;
  return Response.json(
    { total, page, pageSize, rows: rows.slice(start, start + pageSize) },
    { headers: { "Cache-Control": "no-store" } },
  );
}
