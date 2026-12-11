"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { Images, Users } from "lucide-react";
import { useGalleryProgress } from "@/hooks/useGalleryProgress";
import { getPublicGallery, listGalleryPeople } from "@/services/api/galleries";
import type { Person, PublicGallery } from "@/types/api";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { SkeletonGrid } from "@/components/common/SkeletonGrid";
import { GalleryProgressCard } from "@/components/gallery/GalleryProgressCard";
import { ShareLinkBar } from "@/components/gallery/ShareLinkBar";
import { PeopleGrid } from "@/components/people/PeopleGrid";

export default function PublicGalleryPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  const { progress, error: progressError, loading: progressLoading } = useGalleryProgress(token, true);
  const [gallery, setGallery] = useState<PublicGallery | null>(null);
  const [people, setPeople] = useState<Person[]>([]);
  const [loadingPeople, setLoadingPeople] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    if (!progress || progress.status !== "READY") return;
    let cancelled = false;
    setLoadingPeople(true);
    Promise.all([getPublicGallery(token), listGalleryPeople(token, 100, 0)])
      .then(([gal, ppl]) => {
        if (cancelled) return;
        setGallery(gal);
        setPeople(ppl.items);
        setLoadError(null);
      })
      .catch((err) => {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : "Failed to load people.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingPeople(false);
      });
    return () => {
      cancelled = true;
    };
  }, [token, progress?.status]);

  if (progressLoading) {
    return <SkeletonGrid count={10} variant="person" />;
  }

  if (progressError) {
    return <ErrorBanner message={progressError} />;
  }

  if (!progress || progress.status !== "READY") {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-2xl font-bold text-slate-900">Preparing Gallery</h1>
          <ShareLinkBar publicToken={token} />
        </div>
        {progress && <GalleryProgressCard progress={progress} />}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border-b border-slate-200 pb-5 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            {gallery?.title || "Shared Photo Gallery"}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            {people.length} {people.length === 1 ? "person" : "people"} detected · {gallery?.processed_files ?? 0}{" "}
            photographs
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            href={`/g/${token}`}
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-2 text-sm font-medium text-white"
          >
            <Users className="h-4 w-4" />
            <span>People</span>
          </Link>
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

      {loadError && <ErrorBanner message={loadError} />}

      {loadingPeople ? (
        <SkeletonGrid count={10} variant="person" />
      ) : (
        <PeopleGrid people={people} publicToken={token} />
      )}
    </div>
  );
}
