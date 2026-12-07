import "server-only";
import { NextRequest, NextResponse } from "next/server";
import { getBatchHistoryDetail } from "@/lib/api/batches";
import { getLocalRuntime } from "@/lib/config/local-runtime";
export const dynamic = "force-dynamic";
export const runtime = "nodejs";
const headers = { "Cache-Control": "no-store" };
export async function GET(request: NextRequest) {
  const local = getLocalRuntime();
  const origin = request.headers.get("origin");
  if (request.headers.get("host") !== local.frontendHost ||
      (origin && origin !== local.frontendOrigin) ||
      request.headers.get("sec-fetch-site") === "cross-site" ||
      request.headers.get("x-import-request") !== "1") {
    return NextResponse.json({error:"Request rejected."},{status:403,headers});
  }
  try {
    const history = await getBatchHistoryDetail();
    const batches = [...history.batches].sort((a,b)=>b.started_at_utc.localeCompare(a.started_at_utc)).slice(0,20).map(b=>({
      batch_id:b.batch_id,report_date:b.report_date,run_id:b.run_id,status:b.status,
      database_status:b.database_status,report_count:b.report_count,started_at_utc:b.started_at_utc
    }));
    return NextResponse.json({batches,unreadable:history.unreadable_manifest_count,total:history.total},{headers});
  } catch {
    return NextResponse.json({error:"Batch history unavailable. Check the local backend."},{status:503,headers});
  }
}
