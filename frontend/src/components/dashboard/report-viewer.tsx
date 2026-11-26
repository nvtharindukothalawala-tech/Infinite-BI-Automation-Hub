"use client";

import { useState } from "react";
import Image from "next/image";

import {
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Download,
  ExternalLink,
  ImageOff,
} from "lucide-react";

export function ReportViewer({
  previewUrl,
  downloadUrl,
  width,
  height,
}: {
  previewUrl: string;
  downloadUrl: string;
  width: number;
  height: number;
}) {
  const [zoom, setZoom] = useState(100);
  const [failed, setFailed] = useState(false);

  return (
    <section className="min-w-0 rounded-xl border border-slate-200 bg-white p-3 shadow-sm sm:p-5">

      <div className="flex flex-wrap items-center justify-between gap-3">

        <div>
          <h2 className="font-semibold text-slate-900">
            Daily Report Preview
          </h2>

          <p className="mt-1 text-xs text-slate-500">
            Archived PNG report
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">

          <button
            type="button"
            aria-label="Zoom out"
            disabled={zoom <= 50 || failed}
            onClick={() =>
              setZoom((value) =>
                Math.max(50, value - 25)
              )
            }
            className="rounded-md border border-slate-200 p-2 hover:bg-slate-50 disabled:opacity-40"
          >
            <ZoomOut className="h-4 w-4" />
          </button>

          <span className="min-w-12 text-center text-xs tabular-nums">
            {zoom}%
          </span>

          <button
            type="button"
            aria-label="Zoom in"
            disabled={zoom >= 200 || failed}
            onClick={() =>
              setZoom((value) =>
                Math.min(200, value + 25)
              )
            }
            className="rounded-md border border-slate-200 p-2 hover:bg-slate-50 disabled:opacity-40"
          >
            <ZoomIn className="h-4 w-4" />
          </button>

          <button
            type="button"
            aria-label="Reset zoom"
            disabled={failed}
            onClick={() => setZoom(100)}
            className="rounded-md border border-slate-200 p-2 hover:bg-slate-50"
          >
            <RotateCcw className="h-4 w-4" />
          </button>

          <a
            href={previewUrl}
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Open full-size report"
            className="rounded-md border border-slate-200 p-2 hover:bg-slate-50"
          >
            <ExternalLink className="h-4 w-4" />
          </a>

        </div>

      </div>

      <div className="mt-5 max-h-[65dvh] min-w-0 overflow-auto lg:max-h-[780px] rounded-lg border border-slate-200 bg-slate-100 p-3">

        {failed ? (

          <div className="flex min-h-64 flex-col items-center justify-center gap-3 text-slate-500">

            <ImageOff className="h-10 w-10" />

            <p className="text-sm">
              Report preview unavailable.
            </p>

            <p className="text-xs">
              Reload the Report Center to verify the archive.
            </p>

          </div>

        ) : (

          <div
            className="mx-auto max-w-none"
            style={{ width: `${zoom}%` }}
          >
            <Image
              src={previewUrl}
              alt="Archived daily sales reporting document"
              width={width}
              height={height}
              unoptimized
              loading="eager"
              onError={() => setFailed(true)}
              className="h-auto w-full bg-white shadow-sm"
            />
          </div>

        )}

      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">

        <p className="text-xs text-slate-500">
          Original dimensions: {width} x {height} pixels
        </p>

        <a
          href={downloadUrl}
          download
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <Download className="h-4 w-4" />
          Download PNG
        </a>

      </div>

    </section>
  );
}
