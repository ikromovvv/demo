import type { Lang } from "./locale.ts";

export interface BillingSponsor {
  name: string;
  messages: Partial<Record<Lang, string>>;
}

const disclosures = {
  en: "Sponsored message",
  uz: "Homiy xabari",
  ru: "Сообщение спонсора",
  tr: "Sponsor mesajı",
  es: "Mensaje patrocinado",
  pt: "Mensagem patrocinada",
  de: "Gesponserte Nachricht",
  fr: "Message sponsorisé",
} satisfies Record<Lang, string>;

export function billingSponsor(
  billing: { plan: string; subscription: { active: boolean } | null; sponsor?: BillingSponsor },
  lang: Lang,
) {
  if (billing.plan !== "free" || (billing.subscription !== null && billing.subscription?.active !== false)) return null;
  const name = billing.sponsor?.name;
  const message = billing.sponsor?.messages?.[lang];
  if (typeof name !== "string" || !name.trim() || typeof message !== "string" || !message.trim()) return null;
  return { name, message, disclosure: disclosures[lang] };
}
