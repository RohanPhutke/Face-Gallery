export function SkeletonGrid({ count = 12, variant = "photo" }: { count?: number; variant?: "person" | "photo" }) {
  return (
    <div
      className={
        variant === "person"
          ? "grid grid-cols-2 gap-4 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5"
          : "grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4"
      }
    >
      {Array.from({ length: count }).map((_, idx) => (
        <div
          key={idx}
          className="overflow-hidden rounded-2xl border border-slate-200/70 bg-white shadow-xs"
        >
          <div className="aspect-square w-full animate-pulse bg-slate-200/80" />
          {variant === "person" && (
            <div className="space-y-2 p-3">
              <div className="h-3.5 w-2/3 animate-pulse rounded bg-slate-200" />
              <div className="h-3 w-1/3 animate-pulse rounded bg-slate-100" />
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
