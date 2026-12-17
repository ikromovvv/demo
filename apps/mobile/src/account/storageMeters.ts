const storageTypes = ["raw", "replay", "mp4"] as const;
type StorageType = typeof storageTypes[number];

export interface StorageMeter {
  count: number;
  known_bytes: number;
  unknown_count: number;
  limit_bytes: number | null;
  warn: boolean;
  full: boolean;
}

export interface StorageEntitlements {
  storage: { used: number; limit: number; warn: boolean; full: boolean };
  storage_by_type?: Record<StorageType, StorageMeter>;
}

const validCount = (value: unknown): value is number => typeof value === "number" && Number.isSafeInteger(value) && value >= 0;

export function storageRows(data: StorageEntitlements | null) {
  const rows: (Omit<StorageMeter, "count"> & { type: StorageType; count: number | null })[] = [];
  for (const type of storageTypes) {
    const meter = data?.storage_by_type?.[type];
    if (meter && validCount(meter.count) && validCount(meter.known_bytes) && validCount(meter.unknown_count)
      && meter.unknown_count <= meter.count && (meter.limit_bytes === null || validCount(meter.limit_bytes))) {
      rows.push({ ...meter, type });
    } else if (type === "raw") {
      const legacy = data?.storage;
      if (legacy && validCount(legacy.used) && validCount(legacy.limit)) {
        rows.push({ type, count: null, known_bytes: legacy.used, unknown_count: 0, limit_bytes: legacy.limit,
          warn: legacy.warn, full: legacy.full });
      }
    }
  }
  return rows;
}

export function formatStorageBytes(bytes: number, format: (value: number, options?: Intl.NumberFormatOptions) => string): string {
  const units = ["B", "KiB", "MiB", "GiB", "TiB", "PiB"];
  let unit = 0;
  while (bytes >= 1024 && unit < units.length - 1) {
    bytes /= 1024;
    unit++;
  }
  return `${format(bytes, { maximumFractionDigits: unit === 0 ? 0 : 1 })} ${units[unit]}`;
}
