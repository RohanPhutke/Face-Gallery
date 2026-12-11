"use client";

import { useCallback, useEffect, useState } from "react";
import { getGalleryProgress } from "@/services/api/galleries";
import type { GalleryProgress } from "@/types/api";

const TERMINAL_STATUSES = new Set(["READY", "FAILED", "DELETED"]);

export function useGalleryProgress(publicToken: string, enabled = true) {
  const [progress, setProgress] = useState<GalleryProgress | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const data = await getGalleryProgress(publicToken);
      setProgress(data);
      setError(null);
      return data;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load gallery progress.");
      return null;
    } finally {
      setLoading(false);
    }
  }, [publicToken]);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const poll = async () => {
      const data = await refresh();
      if (cancelled) return;
      if (data && !TERMINAL_STATUSES.has(data.status)) {
        timer = setTimeout(poll, 3000);
      }
    };

    poll();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [enabled, refresh]);

  return { progress, error, loading, refresh };
}
