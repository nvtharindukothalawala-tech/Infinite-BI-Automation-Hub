import "server-only";
import { NextRequest } from "next/server";
import { handleAccountRequest } from "@/lib/api/whatsapp-accounts";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export function GET(request: NextRequest) {
  return handleAccountRequest(request, "list");
}

export function POST(request: NextRequest) {
  return handleAccountRequest(request, "create");
}
