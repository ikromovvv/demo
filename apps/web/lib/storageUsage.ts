import type { Entitlements, StorageUsage } from "./api";

const categories = ["raw", "replay", "mp4"] as const;
const units = ["B", "KiB", "MiB", "GiB", "TiB"] as const;

export function storageUsageRows(storage: Entitlements["storage_by_type"]) {
  return storage ? categories.map((category) => ({ category, usage: storage[category] })) : [];
}

export function storageSize(bytes: number, number: (n: number, options?: Intl.NumberFormatOptions) => string) {
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit++;
  }
  return `${number(value, { maximumFractionDigits: unit ? 1 : 0 })} ${units[unit]}`;
}

export function storageQuota(usage: StorageUsage) {
  const { limit_bytes: limit, known_bytes: used, unknown_count: unknown, count } = usage;
  return {
    size: unknown === 0 ? "total" : unknown < count ? "known" : "unknown",
    progress: limit !== null && limit > 0 && unknown === 0
      ? { limit, used: Math.min(used, limit), percent: Math.min(100, (100 * used) / limit) }
      : null,
    status: usage.full ? "full" : usage.warn ? "warn" : null,
  } as const;
}
