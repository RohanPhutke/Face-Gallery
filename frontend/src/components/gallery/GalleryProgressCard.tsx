"use client";

import { CheckCircle2, Loader2, XCircle } from "lucide-react";
import type { GalleryProgress, GalleryStatus } from "@/types/api";
import { ErrorBanner } from "@/components/common/ErrorBanner";

const STATUS_LABELS: Record<GalleryStatus, string> = {
  CREATED: "Queued to start",
  SCANNING: "Scanning Google Drive folders...",
  DOWNLOADING: "Downloading photographs...",
  IMPORTING: "Importing photos into Immich...",
  PROCESSING: "Detecting and grouping faces...",
  READY: "Gallery is ready",
  FAILED: "Processing failed",
  DELETED: "Gallery deleted",
};

function computePercent(progress: GalleryProgress): number {
  if (progress.status === "READY") return 100;
  if (progress.status === "CREATED" || progress.status === "SCANNING") return 12;
  if (progress.total_files <= 0) return 20;

  const dl = progress.downloaded_files / progress.total_files;
  const imp = progress.imported_files / progress.total_files;
  const proc = progress.processed_files / progress.total_files;

  return Math.min(95, Math.max(15, Math.round(15 + dl * 30 + imp * 25 + proc * 25)));
}

export function GalleryProgressCard({ progress }: { progress: GalleryProgress }) {
  const percent = computePercent(progress);
  const isFailed = progress.status === "FAILED";
  const isReady = progress.status === "READY";

  return (
    <div className="mx-auto max-w-2xl rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
      <div className="flex items-center gap-3">
        {isFailed ? (
          <XCircle className="h-6 w-6 text-rose-600" />
        ) : isReady ? (
          <CheckCircle2 className="h-6 w-6 text-emerald-600" />
        ) : (
          <Loader2 className="h-6 w-6 animate-spin text-slate-800" />
        )}
        <div>
          <h2 className="text-lg font-semibold text-slate-900">{STATUS_LABELS[progress.status]}</h2>
          <p className="text-sm text-slate-500">
            This page updates automatically and stays accessible via this shareable link.
          </p>
        </div>
      </div>

      <div className="mt-6">
        <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
          <div
            className={`h-full rounded-full transition-all duration-500 ${
              isFailed ? "bg-rose-500" : isReady ? "bg-emerald-500" : "bg-slate-900"
            }`}
            style={{ width: `${percent}%` }}
          />
        </div>
      </div>

      <dl className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl bg-slate-50 p-3">
          <dt className="text-xs text-slate-500">Discovered</dt>
          <dd className="mt-1 text-xl font-semibold text-slate-900">{progress.total_files}</dd>
        </div>
        <div className="rounded-xl bg-slate-50 p-3">
          <dt className="text-xs text-slate-500">Downloaded</dt>
          <dd className="mt-1 text-xl font-semibold text-slate-900">{progress.downloaded_files}</dd>
        </div>
        <div className="rounded-xl bg-slate-50 p-3">
          <dt className="text-xs text-slate-500">Imported</dt>
          <dd className="mt-1 text-xl font-semibold text-slate-900">{progress.imported_files}</dd>
        </div>
        <div className="rounded-xl bg-slate-50 p-3">
          <dt className="text-xs text-slate-500">Processed</dt>
          <dd className="mt-1 text-xl font-semibold text-slate-900">{progress.processed_files}</dd>
        </div>
      </dl>

      {progress.error_message && (
        <div className="mt-5">
          <ErrorBanner message={progress.error_message} />
        </div>
      )}

      {progress.failed_files > 0 && progress.recent_errors.length > 0 && (
        <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
          <p className="font-semibold">
            {progress.failed_files} file{progress.failed_files === 1 ? "" : "s"} failed during import:
          </p>
          <ul className="mt-2 space-y-1">
            {progress.recent_errors.map((err, idx) => (
              <li key={idx} className="truncate">
                <span className="font-medium">{err.filename}:</span> {err.error_message}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
