import { FolderSearch, Share2, Users } from "lucide-react";
import { CreateGalleryForm } from "@/components/gallery/CreateGalleryForm";

export default function HomePage() {
  return (
    <div className="mx-auto max-w-3xl space-y-12 py-4 sm:py-8">
      <section className="space-y-4 text-center">
        <span className="inline-flex items-center rounded-full border border-slate-200 bg-white px-3.5 py-1 text-xs font-medium text-slate-700 shadow-2xs">
          Powered by Immich Face Recognition
        </span>
        <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-5xl">
          Every guest finds their photos in seconds.
        </h1>
        <p className="mx-auto max-w-xl text-base text-slate-600 sm:text-lg">
          Paste a public Google Drive folder link. We scan every nested folder, group photos by individual faces, and
          generate a shareable gallery link—no sign-in needed for guests.
        </p>
      </section>

      <CreateGalleryForm />

      <section className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-2xs">
          <FolderSearch className="h-5 w-5 text-slate-800" />
          <h2 className="mt-3 text-sm font-semibold text-slate-900">1. Recursive Drive Import</h2>
          <p className="mt-1 text-xs leading-relaxed text-slate-500">
            Discovers JPEG, PNG, WebP, and HEIC photos across nested folders while preserving originals.
          </p>
        </div>
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-2xs">
          <Users className="h-5 w-5 text-slate-800" />
          <h2 className="mt-3 text-sm font-semibold text-slate-900">2. Automatic Face Grouping</h2>
          <p className="mt-1 text-xs leading-relaxed text-slate-500">
            Immich detects and clusters faces so guests can jump straight to every photo they appear in.
          </p>
        </div>
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-2xs">
          <Share2 className="h-5 w-5 text-slate-800" />
          <h2 className="mt-3 text-sm font-semibold text-slate-900">3. Open Public Sharing</h2>
          <p className="mt-1 text-xs leading-relaxed text-slate-500">
            Share one unguessable URL. Anyone with the link can browse and download originals without an account.
          </p>
        </div>
      </section>
    </div>
  );
}
