import "server-only";
import { NextRequest, NextResponse } from "next/server";
import { handleAccountRequest } from "@/lib/api/whatsapp-accounts";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type Context = { params: Promise<{ id: string; permission: string }> };
export async function POST(request: NextRequest, context: Context) {
  const { id, permission } = await context.params;
  if (permission !== "approve" && permission !== "revoke") {
    return NextResponse.json({ error: "Account operation not found." }, { status: 404, headers: { "Cache-Control": "no-store" } });
  }
  return handleAccountRequest(request, permission === "approve" ? "groups/approve" : "groups/revoke", id);
}
