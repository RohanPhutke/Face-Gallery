"use client";

import { useEffect } from "react";
import { ChevronLeft, ChevronRight, Download, X } from "lucide-react";
import { formatBytes, formatDate } from "@/lib/format";
import { resolveApiAssetUrl } from "@/services/api/client";
import type { Photo } from "@/types/api";

interface PhotoViewerModalProps {
  photos: Photo[];
  activeIndex: number;
  onClose: () => void;
  onNavigate: (index: number) => void;
}

export function PhotoViewerModal({ photos, activeIndex, onClose, onNavigate }: PhotoViewerModalProps) {
  const photo = photos[activeIndex];
  const hasPrev = activeIndex > 0;
  const hasNext = activeIndex < photos.length - 1;

  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowLeft" && hasPrev) onNavigate(activeIndex - 1);
      if (e.key === "ArrowRight" && hasNext) onNavigate(activeIndex + 1);
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [activeIndex, hasPrev, hasNext, onClose, onNavigate]);

  if (!photo) return null;

  const isHeic = /heic|heif/i.test(photo.mime_type) || /\.(heic|heif)$/i.test(photo.original_filename);
  // Serve JPEG thumbnail in browser for HEIC originals, otherwise full original image
  const displayUrl = resolveApiAssetUrl(isHeic ? photo.thumbnail_url : photo.original_url);
  const downloadUrl = resolveApiAssetUrl(photo.download_url);

  return (
    <div
      className="fixed inset-0 z-50 flex flex-col bg-slate-950/95 text-white backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
    >
      <div className="flex items-center justify-between border-b border-white/10 px-4 py-3 sm:px-6">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium">{photo.original_filename}</p>
          <p className="text-xs text-slate-400">
            {[
              photo.width && photo.height ? `${photo.width}×${photo.height}` : null,
              formatBytes(photo.file_size),
              formatDate(photo.taken_at),
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <a
            href={downloadUrl}
            download={photo.original_filename}
            className="inline-flex items-center gap-1.5 rounded-lg bg-white px-3.5 py-2 text-xs font-semibold text-slate-900 transition hover:bg-slate-200"
          >
            <Download className="h-4 w-4" />
            <span>Download Original</span>
          </a>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close viewer"
            className="rounded-lg p-2 text-slate-300 transition hover:bg-white/10 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
      </div>

      <div className="relative flex flex-1 items-center justify-center overflow-hidden p-4 sm:p-8">
        {hasPrev && (
          <button
            type="button"
            onClick={() => onNavigate(activeIndex - 1)}
            aria-label="Previous photograph"
            className="absolute left-3 z-10 rounded-full bg-black/50 p-2.5 text-white transition hover:bg-black/80 sm:left-5"
          >
            <ChevronLeft className="h-6 w-6" />
          </button>
        )}

        <img
          src={displayUrl}
          alt={photo.original_filename}
          className="max-h-full max-w-full rounded-lg object-contain shadow-2xl"
        />

        {hasNext && (
          <button
            type="button"
            onClick={() => onNavigate(activeIndex + 1)}
            aria-label="Next photograph"
            className="absolute right-3 z-10 rounded-full bg-black/50 p-2.5 text-white transition hover:bg-black/80 sm:right-5"
          >
            <ChevronRight className="h-6 w-6" />
          </button>
        )}
      </div>
    </div>
  );
}
