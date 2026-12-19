import { connection } from "next/server";
import { adminConfigured, requestIsAdmin } from "@/lib/admin-auth";

export async function GET(request: Request) {
  await connection();
  return Response.json({
    configured: adminConfigured(),
    signedIn: requestIsAdmin(request),
  });
}
