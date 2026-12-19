import { retryTab } from "@/lib/jobs";
import { tabAction } from "@/lib/tab-action";

export async function POST(request: Request) {
  return tabAction(request, (sid, tabId) => retryTab(sid, tabId));
}
