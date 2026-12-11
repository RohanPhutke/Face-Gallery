export function formatBytes(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return "—";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let idx = 0;
  while (value >= 1024 && idx < units.length - 1) {
    value /= 1024;
    idx += 1;
  }
  return `${value.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function isLikelyDriveFolderUrl(raw: string): boolean {
  try {
    const url = new URL(raw.trim());
    if (url.protocol !== "https:" || url.hostname !== "drive.google.com") {
      return false;
    }
    return (
      /^\/drive\/(?:u\/\d+\/)?(?:mobile\/)?folders\/[A-Za-z0-9_-]{10,}/.test(url.pathname) ||
      ((url.pathname === "/open" || url.pathname === "/folderview") && url.searchParams.has("id"))
    );
  } catch {
    return false;
  }
}
