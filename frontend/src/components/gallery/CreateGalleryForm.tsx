"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowRight, Link2, Lock } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { isLikelyDriveFolderUrl } from "@/lib/format";
import { createGallery } from "@/services/api/galleries";
import { ErrorBanner } from "@/components/common/ErrorBanner";

export function CreateGalleryForm() {
  const router = useRouter();
  const { user, token, loading } = useAuth();
  const [folderUrl, setFolderUrl] = useState("");
  const [title, setTitle] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!token) {
      router.push("/login");
      return;
    }

    if (!isLikelyDriveFolderUrl(folderUrl)) {
      setError(
        "Please enter a valid public Google Drive folder URL (e.g. https://drive.google.com/drive/folders/...)."
      );
      return;
    }

    setSubmitting(true);
    try {
      const created = await createGallery(token, {
        source_folder_url: folderUrl.trim(),
        title: title.trim() || undefined,
      });
      router.push(`/g/${created.public_token}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create gallery.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label htmlFor="drive-url" className="mb-1.5 block text-sm font-medium text-slate-800">
            Public Google Drive Folder URL
          </label>
          <div className="relative">
            <Link2 className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              id="drive-url"
              type="url"
              required
              value={folderUrl}
              onChange={(e) => setFolderUrl(e.target.value)}
              placeholder="https://drive.google.com/drive/folders/1AbCdEf..."
              className="w-full rounded-xl border border-slate-300 bg-white py-3 pl-10 pr-4 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
            />
          </div>
          <p className="mt-1.5 text-xs text-slate-500">
            Folder must be shared as &ldquo;Anyone with the link can view&rdquo;. Subfolders are scanned automatically.
          </p>
        </div>

        <div>
          <label htmlFor="gallery-title" className="mb-1.5 block text-sm font-medium text-slate-800">
            Gallery Title <span className="font-normal text-slate-400">(optional)</span>
          </label>
          <input
            id="gallery-title"
            type="text"
            maxLength={255}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g. Maya & Liam Wedding"
            className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
          />
        </div>

        {error && <ErrorBanner message={error} />}

        {!loading && !user ? (
          <div className="flex flex-col items-start justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 sm:flex-row sm:items-center">
            <div className="flex items-center gap-2.5 text-sm text-slate-700">
              <Lock className="h-4 w-4 shrink-0 text-slate-500" />
              <span>Sign in to create a gallery. Shared gallery links remain public for visitors.</span>
            </div>
            <Link
              href="/login"
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-slate-800"
            >
              <span>Sign In / Register</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        ) : (
          <button
            type="submit"
            disabled={submitting || loading}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <span>{submitting ? "Creating Gallery..." : "Create Face Gallery"}</span>
            <ArrowRight className="h-4 w-4" />
          </button>
        )}
      </form>
    </div>
  );
}
