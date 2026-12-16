import { coach_en, coach_uz } from "./coachStrings.ts";
import { more_en, more_uz } from "./more.ts";

const uz = {
  ...coach_uz, ...more_uz,
  server: "Server manzili", login: "Login", password: "Parol", code: "Autentifikator kodi", signIn: "Kirish", signOut: "Chiqish",
  loginLead: "CS2 demolaringiz tahlili, lavhalar va statistika.",
  badServer: "Server manzili notoʻgʻri.", insecure: "Diqqat: bu manzil shifrlanmagan (http). Parol ochiq holda yuboriladi.",
  offline: "Serverga ulanib boʻlmadi.", retry: "Qayta urinish", back: "Orqaga", close: "Yopish",
  dashboard: "Panel", matches: "Matchlar", highlights: "Lavhalar", analytics: "Tahlil", leaderboard: "Reyting", alerts: "Xabarlar",
  welcome: "Xush kelibsiz, {name}", welcomeLead: "Soʻnggi oʻyinlaringiz va koʻrsatkichlaringiz.", latest: "Soʻnggi match", full: "Toʻliq tahlil", yourHl: "Sizning lavhalaringiz",
  rating: "Reyting", kd: "K/D", noMatches: "Hali match yoʻq. Demoni saytda yuklang.", noData: "Sizning tahlil qilingan matchingiz hali yoʻq.",
  noAlerts: "Xabar yoʻq.", readAll: "Hammasi oʻqildi",
  all: "Hammasi", other: "Boshqa", noneHere: "Bu yerda match yoʻq.", games: "{n} ta oʻyin",
  win: "Gʻalaba", loss: "Magʻlubiyat", you: "Siz", opponent: "Raqib", vs: "VS", rounds: "{n} raund", team: "{name} jamoasi",
  verified: "Tasdiqlangan", partially_verified: "Qisman tasdiqlangan", unverified: "Tasdiqlanmagan",
  noHl: "Lavhalar topilmadi.", round: "{n}-raund", kills: "{n} ta kill", notable: "Muhimlari ({n})", open: "Matchni ochish",
  rateOk: "Toʻgʻri aniqlangan", rateBad: "Notoʻgʻri aniqlangan",
  form: "Soʻnggi koʻrsatkich", formHelp: "Oxirgi 5 match; strelkalar oldingi 5 ta bilan solishtiradi.", formNone: "Oxirgi 5 match.",
  trends: "Matchlar boʻyicha trendlar", legend: "Har bir nuqta bitta match, eskisidan yangisiga. Yashil = gʻalaba, qizil = magʻlubiyat.",
  career: "Karyera", entry: "Entry muvaffaqiyati", clutch: "Yutilgan clutchlar", util: "Utility zarar / raund", maps: "Xaritalar boʻyicha", winRate: "gʻalaba",
  lbRule: "Tasdiqlangan matchlardagi oʻrtacha reyting boʻyicha. Kirish uchun {n} ta hisoblangan match kerak.",
  lbYou: "Sizning oʻrningiz", lbCounted: "Matchlaringizdan {n} tasi hisobga olinadi.", lbNeeds: "Reytingda koʻrinish uchun yana {n} ta match kerak.",
  lbEmpty: "Hozircha hech kim roʻyxatda yoʻq.",
  "n.analysis_done": "Match tahlili tayyor", "n.highlight": "Yangi lavha topildi", "n.video_ready": "Video tayyor", "n.video_failed": "Video yozilmadi",
  "n.team_invite": "Jamoaga taklif", "n.friend_request": "Doʻstlik soʻrovi", "n.tournament_start": "Turnir boshlandi", "n.tournament_end": "Turnir tugadi",
  "n.ticket_reply": "Yordam xizmati javob berdi", "n.new_login": "Yangi qurilmadan kirildi", "n.other": "Yangi xabar",
};
const en: typeof uz = {
  ...coach_en, ...more_en,
  server: "Server address", login: "User name", password: "Password", code: "Authenticator code", signIn: "Sign in", signOut: "Sign out",
  loginLead: "CS2 demo analysis, highlights and stats.",
  badServer: "That server address is not valid.", insecure: "Careful: this address is not encrypted (http). Your password would be sent in the clear.",
  offline: "Could not reach the server.", retry: "Try again", back: "Back", close: "Close",
  dashboard: "Home", matches: "Matches", highlights: "Highlights", analytics: "Analytics", leaderboard: "Ranking", alerts: "Alerts",
  welcome: "Welcome, {name}", welcomeLead: "Your latest games and numbers.", latest: "Latest match", full: "Full analysis", yourHl: "Your highlights",
  rating: "Rating", kd: "K/D", noMatches: "No matches yet. Upload a demo on the website.", noData: "You have no analysed matches yet.",
  noAlerts: "No notifications.", readAll: "Mark all read",
  all: "All", other: "Other", noneHere: "No matches here.", games: "{n} games",
  win: "Win", loss: "Loss", you: "You", opponent: "Opponent", vs: "VS", rounds: "{n} rounds", team: "Team {name}",
  verified: "Verified", partially_verified: "Partly verified", unverified: "Unverified",
  noHl: "No highlights found.", round: "Round {n}", kills: "{n} kills", notable: "Notable ({n})", open: "Open match",
  rateOk: "Correctly detected", rateBad: "Wrongly detected",
  form: "Recent form", formHelp: "Last 5 matches; arrows compare them with the 5 before.", formNone: "Last 5 matches.",
  trends: "Trends by match", legend: "Each dot is a match, oldest first. Green = win, red = loss.",
  career: "Career", entry: "Entry success", clutch: "Clutches won", util: "Utility damage / round", maps: "By map", winRate: "wins",
  lbRule: "Average rating over verified matches. You need {n} counted matches to appear.",
  lbYou: "Your place", lbCounted: "{n} of your matches count.", lbNeeds: "{n} more matches needed to appear.",
  lbEmpty: "Nobody is ranked yet.",
  "n.analysis_done": "Match analysis is ready", "n.highlight": "New highlight found", "n.video_ready": "Your video is ready", "n.video_failed": "The video failed",
  "n.team_invite": "Team invitation", "n.friend_request": "Friend request", "n.tournament_start": "Tournament started", "n.tournament_end": "Tournament finished",
  "n.ticket_reply": "Support replied", "n.new_login": "New sign-in to your account", "n.other": "New notification",
};

export type Lang = "uz" | "en";
export type Key = keyof typeof uz;
export const translate = (lang: Lang) => (key: Key, vars: Record<string, string | number> = {}): string =>
  (lang === "uz" ? uz : en)[key].replace(/\{(\w+)\}/g, (_, k) => String(vars[k] ?? ""));
export const notifKey = (kind: string): Key => (`n.${kind}` in uz ? (`n.${kind}` as Key) : "n.other");
