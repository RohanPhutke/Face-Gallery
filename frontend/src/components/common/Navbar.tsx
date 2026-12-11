"use client";

import Link from "next/link";
import { Camera, FolderHeart, LogIn, LogOut, Sparkles } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";

export function Navbar() {
  const { user, loading, logout } = useAuth();

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/85 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link href="/" className="flex items-center gap-2.5 text-slate-900 transition hover:opacity-80">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-900 text-white shadow-sm">
            <Camera className="h-4 w-4" />
          </span>
          <span className="text-lg font-semibold tracking-tight">Face Gallery</span>
        </Link>

        <nav className="flex items-center gap-2 sm:gap-3">
          {!loading && user ? (
            <>
              <Link
                href="/my-galleries"
                className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-100"
              >
                <FolderHeart className="h-4 w-4" />
                <span className="hidden sm:inline">My Galleries</span>
              </Link>
              <Link
                href="/"
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-slate-800"
              >
                <Sparkles className="h-4 w-4" />
                <span>New Gallery</span>
              </Link>
              <button
                type="button"
                onClick={logout}
                title={`Signed in as ${user.email}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-50"
              >
                <LogOut className="h-4 w-4" />
                <span className="hidden md:inline">Sign Out</span>
              </button>
            </>
          ) : (
            <Link
              href="/login"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-800 shadow-xs transition hover:bg-slate-50"
            >
              <LogIn className="h-4 w-4" />
              <span>Creator Sign In</span>
            </Link>
          )}
        </nav>
      </div>
    </header>
  );
}
