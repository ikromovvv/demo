export const languages = {
  en: "English",
  uz: "O‘zbekcha",
  ru: "Русский",
  tr: "Türkçe",
  es: "Español",
  pt: "Português",
  de: "Deutsch",
  fr: "Français",
};

export type Locale = keyof typeof languages;

const keys = [
  "language", "refresh", "title", "intro", "local", "folder", "ready", "paused", "ungranted",
  "grantHelp", "choose", "scan", "scanning", "pause", "resume", "revoke", "queue",
  "failed", "latest", "rounds", "highlights", "empty", "checking", "offlineError", "operationError",
  "revokeTitle", "revokeHelp", "cancel", "added", "revoked", "granted", "applying",
  "retryFailed", "retrying", "requeued", "noneRetried",
  "queue_ready", "queue_delayed", "queue_active", "queue_expired", "queue_done",
  "watchHelp", "watchStart", "watchStop", "watchActive",
] as const;

type Copy = Record<(typeof keys)[number], string>;
type Strings<T extends readonly unknown[]> = { [K in keyof T]: string };
type MessageList = Strings<typeof keys>;
type Messages = { [L in Locale]: MessageList };

const messages = {
  en: [
    "Language", "Refresh", "Demo queue", "Choose a folder to find your CS2 demos and add them to the local queue.",
    "On this device", "Folder access", "Ready to scan", "Paused", "No folder selected",
    "DemoLens can scan one folder you approve.", "Choose folder", "Scan for demos", "Scanning…", "Pause", "Resume",
    "Remove access", "Queue status", "Failed", "Latest local summary", "Rounds", "Highlights",
    "Completed local summaries will appear here.", "Reading local queue…", "Open the DemoLens desktop app to use the local queue.",
    "Couldn’t complete the action. Refresh the queue and try again.", "Remove folder access?",
    "This clears the queue and local summaries. The original demos and any results already uploaded are kept.",
    "Cancel", "Added to the queue", "Folder access removed.", "Folder access granted.", "Updating queue…",
    "Retry failed demos", "Checking for failed demos…", "Returned to the queue", "No failed demos matched files in this folder.",
    "Ready in queue", "Waiting to retry", "Processing", "Awaiting recovery", "Completed",
    "Find new demos in this folder while this window is open.", "Watch folder", "Stop watching", "Folder watch is on",
  ],
  uz: [
    "Til", "Yangilash", "Demolar navbati", "CS2 demolarini topib, lokal navbatga qo‘shish uchun papkani tanlang.",
    "Shu qurilmada", "Papka ruxsati", "Skanerlashga tayyor", "To‘xtatilgan", "Papka tanlanmagan",
    "DemoLens siz ruxsat bergan bitta papkani tekshira oladi.", "Papka tanlash", "Demolarni qidirish", "Qidirilmoqda…", "Pauza", "Davom ettirish",
    "Ruxsatni bekor qilish", "Navbat holati", "Xato", "Oxirgi lokal xulosa", "Raundlar", "Muhim lavhalar",
    "Tayyor lokal xulosalar shu yerda ko‘rinadi.", "Lokal navbat o‘qilmoqda…", "Lokal navbatdan foydalanish uchun DemoLens desktop ilovasini oching.",
    "Amal bajarilmadi. Navbatni yangilab, yana urinib ko‘ring.", "Papka ruxsatini bekor qilasizmi?",
    "Navbat va lokal xulosalar tozalanadi. Asl demolar va avval yuborilgan natijalar saqlanadi.",
    "Bekor qilish", "Navbatga qo‘shildi", "Papka ruxsati bekor qilindi.", "Papka ruxsati berildi.", "Navbat yangilanmoqda…",
    "Xato bergan demolarni qayta navbatga qo‘yish", "Xato bergan demolar qidirilmoqda…", "Navbatga qaytarildi", "Bu papkada xato bergan demolarga mos fayl topilmadi.",
    "Navbatda tayyor", "Qayta urinishni kutmoqda", "Tahlil qilinmoqda", "Tiklanishni kutmoqda", "Tugallangan",
    "Oyna ochiq turganida shu papkadan yangi demolarni qidiring.", "Papkani kuzatish", "Kuzatishni to‘xtatish", "Papka kuzatilmoqda",
  ],
  ru: [
    "Язык", "Обновить", "Очередь демо", "Выберите папку, чтобы найти демо CS2 и добавить их в локальную очередь.",
    "На этом устройстве", "Доступ к папке", "Готово к поиску", "На паузе", "Папка не выбрана",
    "DemoLens может проверять одну папку с вашего разрешения.", "Выбрать папку", "Найти демо", "Идёт поиск…", "Пауза", "Продолжить",
    "Отозвать доступ", "Состояние очереди", "Ошибки", "Последняя локальная сводка", "Раунды", "Хайлайты",
    "Здесь появятся готовые локальные сводки.", "Чтение очереди…", "Откройте приложение DemoLens для работы с локальной очередью.",
    "Не удалось выполнить действие. Обновите очередь и попробуйте снова.", "Отозвать доступ к папке?",
    "Очередь и локальные сводки будут удалены. Исходные демо и ранее отправленные результаты сохранятся.",
    "Отмена", "Добавлено в очередь", "Доступ к папке отозван.", "Доступ к папке предоставлен.", "Обновление очереди…",
    "Повторить обработку демо с ошибками", "Поиск демо с ошибками…", "Возвращено в очередь", "В этой папке нет файлов, соответствующих демо с ошибками.",
    "Готовы в очереди", "Ожидают повтора", "Обрабатываются", "Ожидают восстановления", "Завершены",
    "Ищите новые демо в этой папке, пока окно открыто.", "Следить за папкой", "Прекратить наблюдение", "Наблюдение включено",
  ],
  tr: [
    "Dil", "Yenile", "Demo kuyruğu", "CS2 demolarını bulup yerel kuyruğa eklemek için bir klasör seçin.",
    "Bu cihazda", "Klasör erişimi", "Taramaya hazır", "Duraklatıldı", "Klasör seçilmedi",
    "DemoLens izin verdiğiniz bir klasörü tarayabilir.", "Klasör seç", "Demoları tara", "Taranıyor…", "Duraklat", "Sürdür",
    "Erişimi kaldır", "Kuyruk durumu", "Başarısız", "Son yerel özet", "Raundlar", "Öne çıkanlar",
    "Hazır yerel özetler burada görünür.", "Yerel kuyruk okunuyor…", "Yerel kuyruğu kullanmak için DemoLens masaüstü uygulamasını açın.",
    "İşlem tamamlanamadı. Kuyruğu yenileyip tekrar deneyin.", "Klasör erişimi kaldırılsın mı?",
    "Kuyruk ve yerel özetler silinir. Orijinal demolar ve daha önce yüklenen sonuçlar saklanır.",
    "İptal", "Kuyruğa eklendi", "Klasör erişimi kaldırıldı.", "Klasör erişimi verildi.", "Kuyruk güncelleniyor…",
    "Başarısız demoları yeniden dene", "Başarısız demolar aranıyor…", "Kuyruğa geri alındı", "Bu klasörde başarısız demolarla eşleşen dosya yok.",
    "Kuyrukta hazır", "Tekrar denemeyi bekliyor", "İşleniyor", "Kurtarma bekliyor", "Tamamlandı",
    "Pencere açıkken bu klasörde yeni demoları ara.", "Klasörü izle", "İzlemeyi durdur", "Klasör izleniyor",
  ],
  es: [
    "Idioma", "Actualizar", "Cola de demos", "Elige una carpeta para localizar tus demos de CS2 y añadirlas a la cola local.",
    "En este dispositivo", "Acceso a la carpeta", "Lista para buscar", "En pausa", "Sin carpeta seleccionada",
    "DemoLens puede examinar una carpeta que autorices.", "Elegir carpeta", "Buscar demos", "Buscando…", "Pausar", "Reanudar",
    "Retirar acceso", "Estado de la cola", "Con errores", "Último resumen local", "Rondas", "Jugadas destacadas",
    "Los resúmenes locales terminados aparecerán aquí.", "Leyendo la cola local…", "Abre la aplicación de escritorio DemoLens para usar la cola local.",
    "No se pudo completar la acción. Actualiza la cola y vuelve a intentarlo.", "¿Retirar el acceso a la carpeta?",
    "Se borrarán la cola y los resúmenes locales. Se conservarán las demos originales y los resultados ya enviados.",
    "Cancelar", "Añadidas a la cola", "Acceso a la carpeta retirado.", "Acceso a la carpeta concedido.", "Actualizando la cola…",
    "Reintentar demos con errores", "Buscando demos con errores…", "Devueltas a la cola", "No se encontraron archivos que coincidan con las demos con errores en esta carpeta.",
    "Listas en la cola", "En espera de reintento", "En proceso", "En espera de recuperación", "Completadas",
    "Busca demos nuevas en esta carpeta mientras la ventana esté abierta.", "Vigilar carpeta", "Dejar de vigilar", "Vigilancia activa",
  ],
  pt: [
    "Idioma", "Atualizar", "Fila de demos", "Escolha uma pasta para localizar suas demos de CS2 e adicioná-las à fila local.",
    "Neste dispositivo", "Acesso à pasta", "Pronta para buscar", "Em pausa", "Nenhuma pasta selecionada",
    "O DemoLens pode verificar uma pasta que você autorizar.", "Escolher pasta", "Buscar demos", "Buscando…", "Pausar", "Retomar",
    "Remover acesso", "Estado da fila", "Com falha", "Último resumo local", "Rounds", "Destaques",
    "Os resumos locais concluídos aparecerão aqui.", "Lendo a fila local…", "Abra o aplicativo DemoLens para usar a fila local.",
    "Não foi possível concluir a ação. Atualize a fila e tente novamente.", "Remover o acesso à pasta?",
    "A fila e os resumos locais serão apagados. As demos originais e os resultados já enviados serão mantidos.",
    "Cancelar", "Adicionadas à fila", "Acesso à pasta removido.", "Acesso à pasta concedido.", "Atualizando a fila…",
    "Tentar novamente as demos com falha", "Procurando demos com falha…", "Recolocadas na fila", "Nenhum arquivo desta pasta corresponde às demos com falha.",
    "Prontas na fila", "Aguardando nova tentativa", "Em processamento", "Aguardando recuperação", "Concluídas",
    "Procure novas demos nesta pasta enquanto esta janela estiver aberta.", "Monitorar pasta", "Parar de monitorar", "Monitoramento ativo",
  ],
  de: [
    "Sprache", "Aktualisieren", "Demo-Warteschlange", "Wählen Sie einen Ordner, um Ihre CS2-Demos zur lokalen Warteschlange hinzuzufügen.",
    "Auf diesem Gerät", "Ordnerzugriff", "Bereit zum Suchen", "Pausiert", "Kein Ordner ausgewählt",
    "DemoLens kann einen von Ihnen freigegebenen Ordner durchsuchen.", "Ordner wählen", "Demos suchen", "Suche läuft…", "Pausieren", "Fortsetzen",
    "Zugriff entziehen", "Status der Warteschlange", "Fehlgeschlagen", "Letzte lokale Zusammenfassung", "Runden", "Highlights",
    "Fertige lokale Zusammenfassungen erscheinen hier.", "Lokale Warteschlange wird gelesen…", "Öffnen Sie die DemoLens-Desktop-App, um die lokale Warteschlange zu nutzen.",
    "Die Aktion ist fehlgeschlagen. Aktualisieren Sie die Warteschlange und versuchen Sie es erneut.", "Ordnerzugriff entziehen?",
    "Die Warteschlange und lokale Zusammenfassungen werden gelöscht. Original-Demos und bereits gesendete Ergebnisse bleiben erhalten.",
    "Abbrechen", "Zur Warteschlange hinzugefügt", "Ordnerzugriff entzogen.", "Ordnerzugriff erteilt.", "Warteschlange wird aktualisiert…",
    "Fehlgeschlagene Demos erneut versuchen", "Fehlgeschlagene Demos werden gesucht…", "Wieder in die Warteschlange aufgenommen", "In diesem Ordner wurden keine passenden Dateien für fehlgeschlagene Demos gefunden.",
    "Bereit in der Warteschlange", "Warten auf neuen Versuch", "In Verarbeitung", "Warten auf Wiederherstellung", "Abgeschlossen",
    "Suche in diesem Ordner nach neuen Demos, solange das Fenster geöffnet ist.", "Ordner überwachen", "Überwachung beenden", "Überwachung aktiv",
  ],
  fr: [
    "Langue", "Actualiser", "File des démos", "Choisissez un dossier pour rechercher vos démos CS2 et les ajouter à la file locale.",
    "Sur cet appareil", "Accès au dossier", "Prêt à rechercher", "En pause", "Aucun dossier sélectionné",
    "DemoLens peut rechercher dans un dossier que vous autorisez.", "Choisir un dossier", "Rechercher les démos", "Recherche en cours…", "Mettre en pause", "Reprendre",
    "Retirer l’accès", "État de la file", "En échec", "Dernier résumé local", "Manches", "Temps forts",
    "Les résumés locaux terminés apparaîtront ici.", "Lecture de la file locale…", "Ouvrez l’application DemoLens pour utiliser la file locale.",
    "Impossible de terminer l’action. Actualisez la file et réessayez.", "Retirer l’accès au dossier ?",
    "La file et les résumés locaux seront effacés. Les démos originales et les résultats déjà envoyés seront conservés.",
    "Annuler", "Ajoutées à la file", "Accès au dossier retiré.", "Accès au dossier accordé.", "Mise à jour de la file…",
    "Relancer les démos en échec", "Recherche des démos en échec…", "Remises dans la file", "Aucun fichier de ce dossier ne correspond aux démos en échec.",
    "Prêtes dans la file", "En attente d’une nouvelle tentative", "En cours de traitement", "En attente de récupération", "Terminées",
    "Recherchez de nouvelles démos dans ce dossier tant que la fenêtre est ouverte.", "Surveiller le dossier", "Arrêter la surveillance", "Surveillance active",
  ],
} satisfies Messages;

export function selectLocale(preference: string | null, system: readonly string[]): Locale {
  for (const item of [preference, ...system]) {
    const base = item?.toLowerCase().split(/[-_]/, 1)[0];
    if (base && Object.hasOwn(languages, base)) return base as Locale;
  }
  return "en";
}

export function dictionary(locale: Locale): Copy {
  return Object.fromEntries(keys.map((key, index) => [key, messages[locale][index]])) as Copy;
}
