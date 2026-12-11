"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ExternalLink, RefreshCw, Trash2 } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { deleteGallery, listMyGalleries, retryGallery } from "@/services/api/galleries";
import { formatDate } from "@/lib/format";
import type { CreatorGallery } from "@/types/api";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { ShareLinkBar } from "@/components/gallery/ShareLinkBar";

export default function MyGalleriesPage() {
  const router = useRouter();
  const { user, token, loading: authLoading } = useAuth();
  const [galleries, setGalleries] = useState<CreatorGallery[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadGalleries = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try {
      const res = await listMyGalleries(token);
      setGalleries(res.items);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load galleries.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/login");
      return;
    }
    if (token) {
      loadGalleries();
    }
  }, [authLoading, user, token, router, loadGalleries]);

  const handleRetry = async (galleryId: string) => {
    if (!token) return;
    setBusyId(galleryId);
    try {
      await retryGallery(token, galleryId);
      await loadGalleries();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to retry gallery.");
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (galleryId: string) => {
    if (!token) return;
    if (!window.confirm("Delete this gallery and all stored photographs permanently?")) return;
    setBusyId(galleryId);
    try {
      await deleteGallery(token, galleryId);
      setGalleries((prev) => prev.filter((g) => g.id !== galleryId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete gallery.");
    } finally {
      setBusyId(null);
    }
  };

  if (authLoading || loading) {
    return <div className="py-12 text-center text-sm text-slate-500">Loading your galleries...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">My Galleries</h1>
          <p className="text-sm text-slate-500">Manage galleries you created and copy their public share links.</p>
        </div>
        <Link
          href="/"
          className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-slate-800"
        >
          + New Gallery
        </Link>
      </div>

      {error && <ErrorBanner message={error} />}

      {galleries.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center">
          <p className="text-base font-medium text-slate-800">You haven&apos;t created any galleries yet.</p>
          <Link
            href="/"
            className="mt-4 inline-flex rounded-xl bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
          >
            Create your first gallery
          </Link>
        </div>
      ) : (
        <div className="space-y-3">
          {galleries.map((g) => (
            <div
              key={g.id}
              className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs sm:flex-row sm:items-center"
            >
              <div className="min-w-0 space-y-1">
                <div className="flex items-center gap-2.5">
                  <Link
                    href={`/g/${g.public_token}`}
                    className="truncate text-base font-semibold text-slate-900 hover:underline"
                  >
                    {g.title || "Untitled Gallery"}
                  </Link>
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                    {g.status}
                  </span>
                </div>
                <p className="text-xs text-slate-500">
                  {g.processed_files}/{g.total_files} processed
                  {g.failed_files > 0 ? ` · ${g.failed_files} failed` : ""} · Created {formatDate(g.created_at)}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <ShareLinkBar publicToken={g.public_token} />
                <Link
                  href={`/g/${g.public_token}`}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  <ExternalLink className="h-4 w-4" />
                  <span>Open</span>
                </Link>
                {(g.status === "FAILED" || g.failed_files > 0) && (
                  <button
                    type="button"
                    disabled={busyId === g.id}
                    onClick={() => handleRetry(g.id)}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm font-medium text-amber-800 hover:bg-amber-100 disabled:opacity-50"
                  >
                    <RefreshCw className="h-4 w-4" />
                    <span>Retry</span>
                  </button>
                )}
                <button
                  type="button"
                  disabled={busyId === g.id}
                  onClick={() => handleDelete(g.id)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm font-medium text-rose-700 hover:bg-rose-100 disabled:opacity-50"
                >
                  <Trash2 className="h-4 w-4" />
                  <span>Delete</span>
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
