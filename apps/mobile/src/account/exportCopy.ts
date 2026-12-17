import type { Lang } from "../i18n";

type ExportLabel = "title" | "help" | "save" | "cancel" | "saving" | "saved" | "started" | "error" | "cancelled";

export const exportCopy = {
  uz: {
    title: "Ma’lumotlarim nusxasi",
    help: "JSON faylida profilingiz, matchlar tarixi va boshqa shaxsiy ma’lumotlar bor. Uni faqat o‘zingiz kira oladigan joyga saqlang.",
    save: "JSON faylini yuklab olish", cancel: "Bekor qilish", saving: "Nusxa tayyorlanmoqda…",
    started: "Yuklab olish boshlandi.", saved: "Nusxa yuklab olindi.", error: "Nusxani saqlab bo‘lmadi. Qayta urinib ko‘ring.", cancelled: "Yuklab olish bekor qilindi.",
  },
  en: {
    title: "A copy of my data",
    help: "The JSON file includes your profile, match history and other personal data. Save it somewhere only you can access.",
    save: "Download JSON", cancel: "Cancel", saving: "Preparing your copy…",
    started: "Download started.", saved: "Copy downloaded.", error: "Couldn’t save your copy. Try again.", cancelled: "Download cancelled.",
  },
  ru: {
    title: "Копия моих данных",
    help: "В файле JSON есть ваш профиль, история матчей и другие личные данные. Сохраните его там, где доступ есть только у вас.",
    save: "Скачать JSON", cancel: "Отменить", saving: "Готовим копию…",
    started: "Загрузка началась.", saved: "Копия скачана.", error: "Не удалось сохранить копию. Попробуйте ещё раз.", cancelled: "Загрузка отменена.",
  },
  tr: {
    title: "Verilerimin kopyası",
    help: "JSON dosyası profilinizi, maç geçmişinizi ve diğer kişisel verilerinizi içerir. Yalnızca sizin erişebileceğiniz bir yere kaydedin.",
    save: "JSON dosyasını indir", cancel: "İptal et", saving: "Kopyanız hazırlanıyor…",
    started: "İndirme başladı.", saved: "Kopya indirildi.", error: "Kopya kaydedilemedi. Tekrar deneyin.", cancelled: "İndirme iptal edildi.",
  },
  es: {
    title: "Copia de mis datos",
    help: "El archivo JSON contiene tu perfil, historial de partidas y otros datos personales. Guárdalo donde solo tú tengas acceso.",
    save: "Descargar JSON", cancel: "Cancelar", saving: "Preparando tu copia…",
    started: "Descarga iniciada.", saved: "Copia descargada.", error: "No se pudo guardar la copia. Inténtalo de nuevo.", cancelled: "Descarga cancelada.",
  },
  pt: {
    title: "Cópia dos meus dados",
    help: "O arquivo JSON inclui seu perfil, histórico de partidas e outros dados pessoais. Salve-o onde só você tenha acesso.",
    save: "Baixar JSON", cancel: "Cancelar", saving: "Preparando sua cópia…",
    started: "Download iniciado.", saved: "Cópia baixada.", error: "Não foi possível salvar a cópia. Tente novamente.", cancelled: "Download cancelado.",
  },
  de: {
    title: "Kopie meiner Daten",
    help: "Die JSON-Datei enthält dein Profil, deinen Spielverlauf und weitere persönliche Daten. Speichere sie an einem Ort, auf den nur du Zugriff hast.",
    save: "JSON herunterladen", cancel: "Abbrechen", saving: "Kopie wird vorbereitet…",
    started: "Download gestartet.", saved: "Kopie heruntergeladen.", error: "Speichern fehlgeschlagen. Versuche es erneut.", cancelled: "Download abgebrochen.",
  },
  fr: {
    title: "Copie de mes données",
    help: "Le fichier JSON contient votre profil, votre historique de matchs et d’autres données personnelles. Enregistrez-le dans un espace auquel vous seul avez accès.",
    save: "Télécharger le fichier JSON", cancel: "Annuler", saving: "Préparation de la copie…",
    started: "Téléchargement lancé.", saved: "Copie téléchargée.", error: "Impossible d’enregistrer la copie. Réessayez.", cancelled: "Téléchargement annulé.",
  },
} satisfies Record<Lang, Record<ExportLabel, string>>;
