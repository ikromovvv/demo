import type { Api, Billing } from "../api.ts";

export const BILLING_HISTORY_PAGE_SIZE = 10;
const quotaKeys = ["storage_bytes", "api_keys", "webhooks", "ai_budget_x"] as const;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

function count(value: unknown): number | null {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0 ? value : null;
}

export function billingQuotas(plans: unknown) {
  if (!isRecord(plans)) return [];
  const free = isRecord(plans.free) ? plans.free : {};
  const pro = isRecord(plans.pro) ? plans.pro : {};
  return quotaKeys.flatMap((key) => {
    const limits = { key, free: count(free[key]), pro: count(pro[key]) };
    return limits.free === null && limits.pro === null ? [] : [limits];
  });
}

export function operatorQueueTier(value: unknown): "free" | "pro" | "team" | null {
  return value === "free" || value === "pro" || value === "team" ? value : null;
}

export function billingDate(value: unknown): string | null {
  return typeof value === "string" && Number.isFinite(Date.parse(value)) ? value : null;
}

export function billingHistory(history: unknown) {
  if (!Array.isArray(history)) return [];
  const ids = new Set<number>();
  return history.slice(0, 50).flatMap((row: unknown) => {
    if (!isRecord(row)) return [];
    const id = count(row.id);
    if (id === null || id === 0 || ids.has(id)) return [];
    ids.add(id);
    const kind: "promo" | "admin" | "payment" | "refund" | "other" = row.kind === "promo" || row.kind === "admin" || row.kind === "payment" || row.kind === "refund"
      ? row.kind : "other";
    const days = typeof row.days === "number" && Number.isSafeInteger(row.days) && row.days !== 0 && kind !== "refund"
      ? row.days : null;
    const date = billingDate(row.created_at);
    return [{ id, kind, days, date }];
  });
}

export function billingHistoryPage<T>(history: readonly T[], requested: number) {
  const pages = Math.max(1, Math.ceil(history.length / BILLING_HISTORY_PAGE_SIZE));
  const page = Math.max(1, Math.min(requested, pages));
  const offset = (page - 1) * BILLING_HISTORY_PAGE_SIZE;
  return { page, pages, rows: history.slice(offset, offset + BILLING_HISTORY_PAGE_SIZE) };
}

export function validBilling(value: unknown): value is Billing {
  return isRecord(value) && (value.plan === "free" || value.plan === "pro")
    && (value.subscription == null || (isRecord(value.subscription)
      && typeof value.subscription.active === "boolean"
      && typeof value.subscription.period_end === "string"
      && typeof value.subscription.cancel_at_period_end === "boolean"));
}

export interface BillingSnapshot { revision: number; billing: Billing }

export function createBillingSnapshots() {
  let latest: BillingSnapshot | undefined;

  function record(billing: Billing): BillingSnapshot {
    latest = { revision: (latest?.revision ?? 0) + 1, billing };
    return latest;
  }

  return {
    recordMutation: record,
    async read(fetchBilling: () => Promise<unknown>, signal?: AbortSignal): Promise<BillingSnapshot> {
      const before = latest;
      let response: unknown;
      try {
        response = await fetchBilling();
      } catch (error) {
        if (!signal?.aborted && latest && latest !== before) return latest;
        throw error;
      }
      if (signal?.aborted) throw new Error("Billing read cancelled");
      // A read started before a successful mutation may carry the old plan.
      if (latest && latest !== before) return latest;
      if (!validBilling(response)) throw new Error("Invalid billing response");
      return record(response);
    },
  };
}

export function newestBilling(read: BillingSnapshot, written: BillingSnapshot | null): Billing {
  return written && written.revision > read.revision ? written.billing : read.billing;
}

export type BillingAction = { kind: "promo"; code: string } | { kind: "cancel" | "resume" };

export function createBillingAction(api: Pick<Api, "isCurrentToken" | "call">, token: string | null) {
  let active: AbortController | null = null;
  return {
    cancel() {
      active?.abort();
      active = null;
    },
    async run(action: BillingAction, handlers: { start: () => void; success: (billing: Billing) => void; fail: () => void }) {
      if (active || !api.isCurrentToken(token)) return;
      const controller = new AbortController();
      active = controller;
      handlers.start();
      let timer: ReturnType<typeof setTimeout> | undefined;
      let result: unknown;
      try {
        result = await Promise.race([
          api.call<unknown>(`/billing/${action.kind}`, action.kind === "promo" ? { code: action.code } : undefined, "POST", controller.signal),
          new Promise<null>((resolve) => {
            timer = setTimeout(() => resolve(null), 15_000);
            controller.signal.addEventListener("abort", () => resolve(null), { once: true });
          }),
        ]);
      } catch {
        // An unsuccessful request uses the same retry path as an invalid response.
      } finally {
        clearTimeout(timer);
        if (active === controller) active = null;
      }
      if (!api.isCurrentToken(token, controller.signal)) return;
      if (validBilling(result)) handlers.success(result);
      else {
        controller.abort();
        handlers.fail();
      }
    },
  };
}
