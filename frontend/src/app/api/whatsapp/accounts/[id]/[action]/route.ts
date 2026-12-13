import "server-only";
import { NextRequest, NextResponse } from "next/server";
import { handleAccountRequest } from "@/lib/api/whatsapp-accounts";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type Context = { params: Promise<{ id: string; action: string }> };
function rejected() {
  return NextResponse.json({ error: "Account operation not found." }, { status: 404, headers: { "Cache-Control": "no-store" } });
}

export async function GET(request: NextRequest, context: Context) {
  const { id, action } = await context.params;
  if (action !== "status" && action !== "qr" && action !== "qr-image" && action !== "groups") return rejected();
  return handleAccountRequest(request, action, id);
}

export async function POST(request: NextRequest, context: Context) {
  const { id, action } = await context.params;
  if (action !== "connect" && action !== "disconnect" && action !== "reconnect" && action !== "select" && action !== "report-prepare" && action !== "report-send") return rejected();
  return handleAccountRequest(request, action, id);
}
