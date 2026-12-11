"use client";

import { use, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Images } from "lucide-react";
import { getGalleryPerson, listPersonPhotos } from "@/services/api/galleries";
import { resolveApiAssetUrl } from "@/services/api/client";
import type { Person, Photo } from "@/types/api";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { SkeletonGrid } from "@/components/common/SkeletonGrid";
import { ShareLinkBar } from "@/components/gallery/ShareLinkBar";
import { PhotoGrid } from "@/components/photos/PhotoGrid";

const PAGE_SIZE = 48;

export default function PersonGalleryPage({
  params,
}: {
  params: Promise<{ token: string; personId: string }>;
}) {
  const { token, personId } = use(params);
  const [person, setPerson] = useState<Person | null>(null);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    Promise.all([getGalleryPerson(token, personId), listPersonPhotos(token, personId, PAGE_SIZE, 0)])
      .then(([personData, photoPage]) => {
        if (cancelled) return;
        setPerson(personData);
        setPhotos(photoPage.items);
        setTotal(photoPage.total);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load person gallery.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [token, personId]);

  const loadMore = useCallback(async () => {
    setLoadingMore(true);
    try {
      const next = await listPersonPhotos(token, personId, PAGE_SIZE, photos.length);
      setPhotos((prev) => [...prev, ...next.items]);
      setTotal(next.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load more photos.");
    } finally {
      setLoadingMore(false);
    }
  }, [token, personId, photos.length]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-5">
        <div className="flex items-center gap-4">
          <Link
            href={`/g/${token}`}
            className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
            aria-label="Back to People"
          >
            <ArrowLeft className="h-4 w-4" />
          </Link>

          {person && (
            <div className="flex items-center gap-3.5">
              <img
                src={resolveApiAssetUrl(person.thumbnail_url)}
                alt={person.display_name || "Person"}
                className="h-14 w-14 rounded-2xl border border-slate-200 object-cover shadow-xs"
              />
              <div>
                <h1 className="text-xl font-bold text-slate-900 sm:text-2xl">
                  {person.display_name || "Detected Person"}
                </h1>
                <p className="text-sm text-slate-500">
                  {total} {total === 1 ? "photograph" : "photographs"}
                </p>
              </div>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2">
          <Link
            href={`/g/${token}/photos`}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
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
