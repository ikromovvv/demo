export const accountStrings = {
  en: {
    security: "2FA", keys: "API keys", hooks: "Webhooks", deletion: "Delete account",
    loading: "Loading…", failed: "The request could not be completed.", retry: "Retry",
    teamOwner: "Transfer ownership of your teams or delete them before deleting your account.",
    invalidCode: "Check the code and try again.", invalidPassword: "Check your current password.", rateLimited: "Too many attempts. Wait a moment and retry.",
    cancel: "Cancel", done: "Done", confirm: "Confirm", password: "Current password",
    enabled: "Two-factor sign-in is on", disabled: "Two-factor sign-in is off",
    recoveryLeft: "Unused recovery codes", setup: "Set up 2FA", enable: "Enable 2FA", disable: "Disable 2FA",
    setupHelp: "Add a time-based account named DemoLens in your authenticator app. Enter this key there, then confirm with the six-digit code.",
    code: "Six-digit code or recovery code", setupCode: "Six-digit code",
    recovery: "Save these recovery codes in a secure place. Each works once and is shown only here.",
    copySecret: "Save this secret in a secure place. It is shown only here.",
    apiHelp: "Choose which permissions the new key will have.",
    keyName: "Key name", createKey: "Create key", revoke: "Revoke key",
    revokeWarning: "Requests using this key will stop working.",
    revoked: "Revoked", uses: "Requests", noKeys: "No API keys yet.",
    hookHelp: "Choose a public HTTPS endpoint and the events it should receive.",
    url: "Webhook URL", createHook: "Create webhook", deleteHook: "Delete webhook",
    hookWarning: "This endpoint will stop receiving events.",
    hookActive: "Active", hookInactive: "Inactive", hookEnable: "Re-enable",
    hookTest: "Send test", hookTestOk: "Test delivered", hookTestFailed: "Test delivery failed", noHooks: "No webhooks yet.",
    deleteWarning: "Permanently delete your account and sign out. This cannot be undone.",
    deleteStart: "Review account deletion", typeUser: "Type your username", deleteFinal: "Permanently delete account",
  },
  uz: {
    security: "2FA", keys: "API kalitlari", hooks: "Webhooklar", deletion: "Akkauntni o‘chirish",
    loading: "Yuklanmoqda…", failed: "So‘rovni bajarib bo‘lmadi.", retry: "Qayta urinish",
    teamOwner: "Akkauntni o‘chirishdan oldin jamoalaringiz egasini almashtiring yoki jamoalarni o‘chiring.",
    invalidCode: "Kodni tekshirib, qayta urinib ko‘ring.", invalidPassword: "Joriy parolni tekshiring.", rateLimited: "Urinishlar soni oshib ketdi. Biroz kutib, qayta urining.",
    cancel: "Bekor qilish", done: "Tayyor", confirm: "Tasdiqlash", password: "Joriy parol",
    enabled: "Ikki bosqichli kirish yoqilgan", disabled: "Ikki bosqichli kirish o‘chiq",
    recoveryLeft: "Ishlatilmagan tiklash kodlari", setup: "2FA sozlash", enable: "2FA yoqish", disable: "2FA o‘chirish",
    setupHelp: "Autentifikator ilovasida DemoLens nomli vaqtga bog‘liq akkaunt qo‘shing. Kalitni kiriting va olti xonali kod bilan tasdiqlang.",
    code: "Olti xonali kod yoki tiklash kodi", setupCode: "Olti xonali kod",
    recovery: "Tiklash kodlarini xavfsiz joyda saqlang. Har biri bir marta ishlaydi va faqat shu yerda ko‘rsatiladi.",
    copySecret: "Maxfiy kalitni xavfsiz joyda saqlang. U faqat shu yerda ko‘rsatiladi.",
    apiHelp: "Yangi kalit uchun kerakli ruxsatlarni tanlang.",
    keyName: "Kalit nomi", createKey: "Kalit yaratish", revoke: "Kalitni bekor qilish",
    revokeWarning: "Bu kalitdan foydalanadigan so‘rovlar ishlamay qoladi.",
    revoked: "Bekor qilingan", uses: "So‘rovlar", noKeys: "Hali API kalitlari yo‘q.",
    hookHelp: "Ochiq HTTPS manzil va unga yuboriladigan hodisalarni tanlang.",
    url: "Webhook manzili", createHook: "Webhook yaratish", deleteHook: "Webhookni o‘chirish",
    hookWarning: "Bu manzilga hodisalar yuborilishi to‘xtaydi.",
    hookActive: "Faol", hookInactive: "Nofaol", hookEnable: "Qayta yoqish",
    hookTest: "Sinov yuborish", hookTestOk: "Sinov yetkazildi", hookTestFailed: "Sinovni yetkazib bo‘lmadi", noHooks: "Hali webhooklar yo‘q.",
    deleteWarning: "Akkauntingiz butunlay o‘chiriladi va tizimdan chiqasiz. Bu amalni qaytarib bo‘lmaydi.",
    deleteStart: "O‘chirish shartlarini ko‘rish", typeUser: "Foydalanuvchi nomingizni kiriting", deleteFinal: "Akkauntni butunlay o‘chirish",
  },
} as const;

export function accountErrorLabel(lang: keyof typeof accountStrings, status?: number, code?: string): string {
  const words = accountStrings[lang];
  if (code === "otp_invalid") return words.invalidCode;
  if (code === "bad_password" || code === "invalid_password") return words.invalidPassword;
  if (code === "team_owner") return words.teamOwner;
  if (status === 429) return words.rateLimited;
  return words.failed;
}
