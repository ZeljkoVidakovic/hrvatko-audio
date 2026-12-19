import { clearFailed } from "@/lib/jobs";
import { tabAction } from "@/lib/tab-action";

export async function POST(request: Request) {
  return tabAction(request, (sid, tabId) => clearFailed(sid, tabId));
}
