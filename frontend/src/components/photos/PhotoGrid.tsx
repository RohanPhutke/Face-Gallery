"use client";

import { useState } from "react";
import { Download, Images } from "lucide-react";
import { resolveApiAssetUrl } from "@/services/api/client";
import type { Photo } from "@/types/api";
import { PhotoViewerModal } from "@/components/photos/PhotoViewerModal";

interface PhotoGridProps {
  photos: Photo[];
  total: number;
  hasMore: boolean;
  loadingMore: boolean;
  onLoadMore: () => void;
}

export function PhotoGrid({ photos, total, hasMore, loadingMore, onLoadMore }: PhotoGridProps) {
  const [viewerIndex, setViewerIndex] = useState<number | null>(null);

  if (photos.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
        <Images className="mx-auto h-10 w-10 text-slate-300" />
        <h3 className="mt-3 text-base font-semibold text-slate-900">No photographs found</h3>
        <p className="mt-1 text-sm text-slate-500">There are no processed photographs in this view yet.</p>
      </div>
    );
  }

  return (
    <div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
        {photos.map((photo, idx) => (
          <div
            key={photo.id}
            className="group relative overflow-hidden rounded-xl border border-slate-200/80 bg-slate-100 shadow-xs"
          >
            <button
              type="button"
              onClick={() => setViewerIndex(idx)}
              className="block aspect-square w-full overflow-hidden text-left focus:outline-none"
            >
              <img
                src={resolveApiAssetUrl(photo.thumbnail_url)}
                alt={photo.original_filename}
                loading="lazy"
                className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
              />
            </button>

            <a
              href={resolveApiAssetUrl(photo.download_url)}
              download={photo.original_filename}
              title={`Download ${photo.original_filename}`}
              className="absolute bottom-2 right-2 flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900/75 text-white opacity-90 backdrop-blur-xs transition hover:bg-slate-900 sm:opacity-0 sm:group-hover:opacity-100"
            >
              <Download className="h-4 w-4" />
            </a>
          </div>
        ))}
      </div>

      {hasMore && (
        <div className="mt-8 flex justify-center">
          <button
            type="button"
            onClick={onLoadMore}
            disabled={loadingMore}
            className="rounded-xl border border-slate-300 bg-white px-5 py-2.5 text-sm font-medium text-slate-800 shadow-xs transition hover:bg-slate-50 disabled:opacity-60"
          >
            {loadingMore ? "Loading..." : `Load More (${photos.length} of ${total})`}
          </button>
        </div>
      )}

      {viewerIndex !== null && (
        <PhotoViewerModal
          photos={photos}
          activeIndex={viewerIndex}
          onClose={() => setViewerIndex(null)}
          onNavigate={setViewerIndex}
        />
      )}
    </div>
  );
}
