import { connection } from "next/server";
import { publicSiteConfig } from "@/lib/site-config";

export async function GET() {
  await connection();
  return Response.json(publicSiteConfig(), { headers: { "Cache-Control": "no-store" } });
}
