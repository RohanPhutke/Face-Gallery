"use client";

import { use, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Images, Users } from "lucide-react";
import { getPublicGallery, listAllGalleryPhotos } from "@/services/api/galleries";
import type { Photo, PublicGallery } from "@/types/api";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { SkeletonGrid } from "@/components/common/SkeletonGrid";
import { ShareLinkBar } from "@/components/gallery/ShareLinkBar";
import { PhotoGrid } from "@/components/photos/PhotoGrid";

const PAGE_SIZE = 48;

export default function AllPhotosPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  const [gallery, setGallery] = useState<PublicGallery | null>(null);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    Promise.all([getPublicGallery(token), listAllGalleryPhotos(token, PAGE_SIZE, 0)])
      .then(([gal, page]) => {
        if (cancelled) return;
        setGallery(gal);
        setPhotos(page.items);
        setTotal(page.total);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load photographs.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  const loadMore = useCallback(async () => {
    setLoadingMore(true);
    try {
      const next = await listAllGalleryPhotos(token, PAGE_SIZE, photos.length);
      setPhotos((prev) => [...prev, ...next.items]);
      setTotal(next.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load more photographs.");
    } finally {
      setLoadingMore(false);
    }
  }, [token, photos.length]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border-b border-slate-200 pb-5 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            {gallery?.title || "Shared Photo Gallery"} — All Photos
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            {total} {total === 1 ? "photograph" : "photographs"} in chronological order
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            href={`/g/${token}`}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <Users className="h-4 w-4" />
            <span>People</span>
          </Link>
          <Link
            href={`/g/${token}/photos`}
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-2 text-sm font-medium text-white"
          >
            <Images className="h-4 w-4" />
            <span>All Photos</span>
          </Link>
          <ShareLinkBar publicToken={token} />
        </div>
      </div>

      {error && <ErrorBanner message={error} />}

      {loading ? (
        <SkeletonGrid count={12} variant="photo" />
      ) : (
        <PhotoGrid
          photos={photos}
          total={total}
          hasMore={photos.length < total}
          loadingMore={loadingMore}
          onLoadMore={loadMore}
        />
      )}
    </div>
  );
}
