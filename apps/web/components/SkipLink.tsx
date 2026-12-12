"use client";

import { useT } from "@/lib/i18n";

export function SkipLink() {
  const t = useT();
  return (
    <a href="#main" className="sr-only-focusable fixed left-4 top-4 z-50 rounded-lg bg-primary px-4 py-2 text-sm font-semibold">
      {t("shell.skip")}
    </a>
  );
}
