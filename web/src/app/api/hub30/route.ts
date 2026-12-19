import { connection } from "next/server";
import { publicSiteConfig } from "@/lib/site-config";

export async function GET() {
  await connection();
  const site = publicSiteConfig();
  return Response.json({
    payload: site.payload,
    lines: site.payload.replace(/\n$/, "").split("\n").length,
    donation: {
      recipient: site.recipient,
      iban: site.iban,
      model: site.model,
      amount: site.amount,
      description: site.description,
      email: site.email,
    },
    barcode: site.barcode,
  });
}
