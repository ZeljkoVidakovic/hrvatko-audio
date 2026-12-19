import { connection } from "next/server";
import { renderBarcode } from "@/lib/site-config";

export async function GET() {
  await connection();
  const image = await renderBarcode();
  return new Response(new Uint8Array(image.body), {
    headers: {
      "Content-Type": image.type,
      "Cache-Control": "no-store",
    },
  });
}
