import { getLocalRuntime } from "@/lib/config/local-runtime";
import { z } from "zod";

import { ApiError } from "@/lib/api/client";

import {
  getReportFile,
} from "@/lib/api/report-files";

export const runtime = "nodejs";

export const dynamic = "force-dynamic";

const querySchema = z.object({
  report_date: z.iso.date(),
  batch_id: z.string()
    .min(1)
    .max(100)
    .regex(/^[A-Za-z0-9_-]+$/),
  kind: z.enum([
    "image",
    "png",
    "formula",
    "values",
  ]),
});

const securityHeaders = {
  "Cache-Control":
    "private, no-store, max-age=0",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "no-referrer",
};

function errorResponse(
  message: string,
  status: number,
) {
  return Response.json(
    { error: message },
    {
      status,
      headers: securityHeaders,
    },
  );
}

export async function GET(request: Request) {

  const host = request.headers.get("host");

  if (
    host !== getLocalRuntime().frontendHost &&
    host !== getLocalRuntime().localhostHost
  ) {
    return errorResponse(
      "Host not permitted.",
      403,
    );
  }

  if (
    request.headers.get("sec-fetch-site")
      === "cross-site"
  ) {
    return errorResponse(
      "Cross-site file access denied.",
      403,
    );
  }

  const params = new URL(
    request.url
  ).searchParams;

  const allowedKeys = [
    "report_date",
    "batch_id",
    "kind",
  ];

  if (
    [...params.keys()].some(
      (key) => !allowedKeys.includes(key)
    ) ||
    allowedKeys.some(
      (key) => params.getAll(key).length !== 1
    )
  ) {
    return errorResponse(
      "Invalid report request.",
      400,
    );
  }

  const parsed = querySchema.safeParse({
    report_date: params.get("report_date"),
    batch_id: params.get("batch_id"),
    kind: params.get("kind"),
  });

  if (!parsed.success) {
    return errorResponse(
      "Invalid report parameters.",
      400,
    );
  }

  try {

    const input = parsed.data;

    const file = await getReportFile(
      input.report_date,
      input.batch_id,
      input.kind,
    );

    const disposition =
      input.kind === "image"
        ? "inline"
        : "attachment";

    return new Response(file.buffer, {
      status: 200,
      headers: {
        ...securityHeaders,
        "Content-Type": file.contentType,
        "Content-Length": String(file.size),
        "Content-Disposition":
          `${disposition}; filename="${file.filename}"`,
        "X-Report-SHA256": file.sha256,
        "X-Distribution-Enabled": "false",
      },
    });

  } catch (error) {

    if (error instanceof ApiError) {

      const status =
        [400, 403, 404, 409, 413, 422, 503]
          .includes(error.status)
          ? error.status
          : 502;

      return errorResponse(
        "Report retrieval or validation failed.",
        status,
      );
    }

    return errorResponse(
      "Report service unavailable.",
      502,
    );
  }
}
