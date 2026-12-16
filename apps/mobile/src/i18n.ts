const uz = {
  server: "Server manzili", login: "Login", password: "Parol", code: "Autentifikator kodi", signIn: "Kirish", signOut: "Chiqish",
  badServer: "Server manzili notoʻgʻri.", insecure: "Diqqat: bu manzil shifrlanmagan (http). Parol ochiq holda yuboriladi.",
  offline: "Serverga ulanib boʻlmadi.", matches: "Matchlar", analytics: "Tahlil", alerts: "Xabarlar", back: "Orqaga", retry: "Qayta urinish",
  noMatches: "Hali match yoʻq. Demoni saytda yuklang.", noData: "Tahlil uchun maʼlumot yetarli emas.", noAlerts: "Xabar yoʻq.",
  win: "Gʻalaba", loss: "Magʻlubiyat", highlights: "Lavhalar", round: "{n}-raund", career: "Umumiy", maps: "Xaritalar", winRate: "gʻalaba",
  readAll: "Hammasi oʻqildi",
  "n.analysis_done": "Match tahlili tayyor", "n.highlight": "Yangi lavha topildi", "n.video_ready": "Video tayyor", "n.video_failed": "Video yozilmadi",
  "n.team_invite": "Jamoaga taklif", "n.friend_request": "Doʻstlik soʻrovi", "n.tournament_start": "Turnir boshlandi", "n.tournament_end": "Turnir tugadi",
  "n.ticket_reply": "Yordam xizmati javob berdi", "n.new_login": "Yangi qurilmadan kirildi", "n.other": "Yangi xabar",
};
const en: typeof uz = {
  server: "Server address", login: "User name", password: "Password", code: "Authenticator code", signIn: "Sign in", signOut: "Sign out",
  badServer: "That server address is not valid.", insecure: "Careful: this address is not encrypted (http). Your password would be sent in the clear.",
  offline: "Could not reach the server.", matches: "Matches", analytics: "Analytics", alerts: "Alerts", back: "Back", retry: "Try again",
  noMatches: "No matches yet. Upload a demo on the website.", noData: "Not enough data to analyse yet.", noAlerts: "No notifications.",
  win: "Win", loss: "Loss", highlights: "Highlights", round: "Round {n}", career: "Overall", maps: "Maps", winRate: "wins",
  readAll: "Mark all read",
  "n.analysis_done": "Match analysis is ready", "n.highlight": "New highlight found", "n.video_ready": "Your video is ready", "n.video_failed": "The video failed",
  "n.team_invite": "Team invitation", "n.friend_request": "Friend request", "n.tournament_start": "Tournament started", "n.tournament_end": "Tournament finished",
  "n.ticket_reply": "Support replied", "n.new_login": "New sign-in to your account", "n.other": "New notification",
};

export type Lang = "uz" | "en";
export type Key = keyof typeof uz;
export const translate = (lang: Lang) => (key: Key, vars: Record<string, string | number> = {}): string =>
  (lang === "uz" ? uz : en)[key].replace(/\{(\w+)\}/g, (_, k) => String(vars[k] ?? ""));
export const notifKey = (kind: string): Key => (`n.${kind}` in uz ? (`n.${kind}` as Key) : "n.other");
