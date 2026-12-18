"""Translated console text and language detection for the render agent."""

import locale
import os
import re
import sys

LANGUAGES = ("en", "uz", "ru", "tr", "es", "pt", "de", "fr")

# Each row follows LANGUAGES. Keep placeholders identical across translations.
_TEXT = {
    "description": (
        "DemoLens video render agent",
        "DemoLens video render agenti",
        "Агент рендеринга видео DemoLens",
        "DemoLens video işleme aracısı",
        "Agente de renderizado de vídeo de DemoLens",
        "Agente de renderização de vídeo DemoLens",
        "DemoLens-Agent zum Rendern von Videos",
        "Agent de rendu vidéo DemoLens",
    ),
    "lang": (
        "choose the console language",
        "konsol tilini tanlash",
        "выбрать язык консоли",
        "konsol dilini seç",
        "elegir el idioma de la consola",
        "escolher o idioma do console",
        "Konsolensprache wählen",
        "choisir la langue de la console",
    ),
    "help": (
        "show this help and exit",
        "yordamni ko‘rsatish va chiqish",
        "показать справку и выйти",
        "bu yardımı göster ve çık",
        "mostrar esta ayuda y salir",
        "mostrar esta ajuda e sair",
        "diese Hilfe anzeigen und beenden",
        "afficher cette aide et quitter",
    ),
    "options": ("options", "parametrlar", "параметры", "seçenekler", "opciones", "opções", "Optionen", "options"),
    "usage": ("usage:", "foydalanish:", "использование:", "kullanım:", "uso:", "uso:", "Aufruf:", "utilisation :"),
    "once": (
        "process at most one job, then exit",
        "ko‘pi bilan bitta vazifani bajarib chiqish",
        "выполнить не более одного задания и выйти",
        "en fazla bir işi işle ve çık",
        "procesar como máximo un trabajo y salir",
        "processar no máximo uma tarefa e sair",
        "höchstens einen Auftrag bearbeiten und beenden",
        "traiter au plus une tâche et quitter",
    ),
    "version_help": (
        "print the agent version and exit",
        "agent versiyasini ko‘rsatish va chiqish",
        "вывести версию агента и выйти",
        "aracı sürümünü yazdır ve çık",
        "mostrar la versión del agente y salir",
        "mostrar a versão do agente e sair",
        "Agentenversion ausgeben und beenden",
        "afficher la version de l’agent et quitter",
    ),
    "install_help": (
        "start the agent when you sign in to this computer",
        "kompyuterga kirganingizda agentni ishga tushirish",
        "запускать агент при входе в систему",
        "bu bilgisayarda oturum açınca aracıyı başlat",
        "iniciar el agente al abrir sesión en este equipo",
        "iniciar o agente ao entrar neste computador",
        "Agenten bei der Anmeldung an diesem Computer starten",
        "lancer l’agent à l’ouverture de session sur cet ordinateur",
    ),
    "uninstall_help": (
        "remove the auto-start entry",
        "avtomatik ishga tushirish yozuvini o‘chirish",
        "удалить запись автозапуска",
        "otomatik başlatma kaydını kaldır",
        "quitar la entrada de inicio automático",
        "remover a entrada de inicialização automática",
        "Autostarteintrag entfernen",
        "supprimer l’entrée de démarrage automatique",
    ),
    "status_help": (
        "show link, token protection and auto-start state, then exit",
        "ulanish, token himoyasi va avtomatik ishga tushirish holatini ko‘rsatish va chiqish",
        "показать привязку, защиту токена и состояние автозапуска, затем выйти",
        "bağlantı, belirteç koruması ve otomatik başlatma durumunu göster ve çık",
        "mostrar la vinculación, protección del token e inicio automático, y salir",
        "mostrar o vínculo, a proteção do token e a inicialização automática e sair",
        "Verknüpfung, Tokenschutz und Autostartstatus anzeigen und beenden",
        "afficher l’association, la protection du jeton et l’état du démarrage automatique, puis quitter",
    ),
    "worker_help": (
        "server mode: disable automatic demo import, finish the active job before stopping and trim the demo cache",
        "server rejimi: avtomatik demo importini o‘chirish, to‘xtashdan oldin joriy vazifani yakunlash va demo keshini qisqartirish",
        "режим сервера: выключить автоматический импорт демо, завершать текущее задание перед остановкой и ограничивать кэш демо",
        "sunucu modu: otomatik demo içe aktarmayı kapat, durmadan önce etkin işi bitir ve demo önbelleğini küçült",
        "modo servidor: desactivar la importación automática de demos, terminar el trabajo activo antes de parar y recortar la caché de demos",
        "modo servidor: desativar a importação automática de demos, concluir a tarefa em andamento antes de parar e reduzir o cache de demos",
        "Servermodus: automatischen Demo-Import abschalten, laufenden Auftrag vor dem Stopp beenden und Demo-Cache verkleinern",
        "mode serveur : désactiver l’importation automatique des démos, terminer la tâche en cours avant l’arrêt et réduire le cache des démos",
    ),
    "demo_import_off": (
        "Automatic demo import is off.",
        "Demolarni avtomatik import qilish o‘chiq.",
        "Автоматический импорт демо выключен.",
        "Otomatik demo içe aktarma kapalı.",
        "La importación automática de demos está desactivada.",
        "A importação automática de demos está desativada.",
        "Der automatische Demo-Import ist aus.",
        "L’importation automatique des démos est désactivée.",
    ),
    "demo_import_invalid": (
        "Automatic demo import is paused. Set DEMO_WATCH_DIR to an existing absolute folder without links, then restart the agent.",
        "Avtomatik demo importi vaqtincha to‘xtatildi. DEMO_WATCH_DIR uchun mavjud papkaning havolasiz mutlaq yo‘lini belgilang va agentni qayta ishga tushiring.",
        "Автоматический импорт демо приостановлен. Укажите в DEMO_WATCH_DIR абсолютный путь к существующей папке без ссылок и перезапустите агент.",
        "Otomatik demo içe aktarma duraklatıldı. DEMO_WATCH_DIR için bağlantı içermeyen, mevcut bir klasörün mutlak yolunu girip aracıyı yeniden başlatın.",
        "La importación automática de demos está en pausa. Indica en DEMO_WATCH_DIR la ruta absoluta de una carpeta existente sin enlaces y reinicia el agente.",
        "A importação automática de demos está pausada. Defina DEMO_WATCH_DIR com o caminho absoluto de uma pasta existente sem links e reinicie o agente.",
        "Der automatische Demo-Import pausiert. Gib in DEMO_WATCH_DIR einen absoluten Pfad zu einem vorhandenen Ordner ohne Verknüpfungen an und starte den Agenten neu.",
        "L’importation automatique des démos est suspendue. Indiquez dans DEMO_WATCH_DIR le chemin absolu d’un dossier existant sans liens, puis redémarrez l’agent.",
    ),
    "demo_import_on": (
        "Automatic demo import is enabled for the configured folder.",
        "Belgilangan papkadan avtomatik demo importi yoqilgan.",
        "Автоматический импорт демо из указанной папки включён.",
        "Yapılandırılan klasörden otomatik demo içe aktarma açık.",
        "La importación automática de demos está activada en la carpeta configurada.",
        "A importação automática de demos está ativada para a pasta configurada.",
        "Der automatische Demo-Import ist für den eingestellten Ordner aktiviert.",
        "L’importation automatique des démos est activée pour le dossier configuré.",
    ),
    "capture_check": (
        "CS2 process",
        "CS2 jarayoni",
        "Процесс CS2",
        "CS2 işlemi",
        "Proceso de CS2",
        "Processo do CS2",
        "CS2-Prozess",
        "Processus CS2",
    ),
    "capture_busy": (
        "Render queue paused until you close CS2.",
        "CS2 yopilguncha video navbati pauzada.",
        "Очередь рендеринга приостановлена до закрытия CS2.",
        "CS2'yi kapatana kadar video işleme kuyruğu duraklatıldı.",
        "La cola de renderizado está en pausa hasta que cierres CS2.",
        "A fila de renderização está pausada até você fechar o CS2.",
        "Die Renderwarteschlange pausiert, bis du CS2 schließt.",
        "La file de rendu est en pause jusqu’à la fermeture de CS2.",
    ),
    "capture_unknown": (
        "Render queue paused because CS2 could not be checked. Check Task Manager.",
        "CS2 holatini tekshirib bo‘lmadi. Video navbati pauzada. Vazifalar dispetcherini tekshiring.",
        "Не удалось проверить состояние CS2. Очередь рендеринга приостановлена. Проверьте диспетчер задач.",
        "CS2 denetlenemediği için video işleme kuyruğu duraklatıldı. Görev Yöneticisi’ni kontrol et.",
        "La cola de renderizado está en pausa porque no se pudo verificar CS2. Revisa el Administrador de tareas.",
        "A fila de renderização está pausada porque não foi possível verificar o CS2. Confira o Gerenciador de Tarefas.",
        "Die Renderwarteschlange pausiert, weil CS2 nicht geprüft werden konnte. Prüfe den Task-Manager.",
        "La file de rendu est en pause, car l’état de CS2 est inconnu. Vérifiez le Gestionnaire des tâches.",
    ),
    "capture_ready": (
        "CS2 is closed. The agent can start capturing.",
        "CS2 yopiq. Agent video yozishni boshlashi mumkin.",
        "CS2 закрыта. Агент может начать запись.",
        "CS2 kapalı. Aracı kayda başlayabilir.",
        "CS2 está cerrado. El agente puede empezar a grabar.",
        "O CS2 está fechado. O agente pode iniciar a gravação.",
        "CS2 ist geschlossen. Der Agent kann die Aufnahme starten.",
        "CS2 est fermé. L’agent peut commencer l’enregistrement.",
    ),
    "disk_low": (
        "Render queue paused. The drive containing the work folder needs at least {minimum} GiB of free space.",
        "Video navbati pauzada. Ish papkasi joylashgan diskda kamida {minimum} GiB bo‘sh joy bo‘lishi kerak.",
        "Очередь рендеринга приостановлена. На диске с рабочей папкой должно быть не менее {minimum} ГиБ свободного места.",
        "Video işleme kuyruğu duraklatıldı. Çalışma klasörünün bulunduğu sürücüde en az {minimum} GiB boş alan olmalı.",
        "La cola de renderizado está en pausa. La unidad de la carpeta de trabajo debe tener al menos {minimum} GiB libres.",
        "A fila de renderização está pausada. A unidade da pasta de trabalho precisa ter pelo menos {minimum} GiB livres.",
        "Die Renderwarteschlange pausiert. Auf dem Laufwerk des Arbeitsordners müssen mindestens {minimum} GiB frei sein.",
        "La file de rendu est en pause. Le disque du dossier de travail doit disposer d’au moins {minimum} Gio d’espace libre.",
    ),
    "disk_unknown": (
        "Render queue paused. Could not check free space on the drive containing the work folder.",
        "Video navbati pauzada. Ish papkasi joylashgan diskdagi bo‘sh joyni tekshirib bo‘lmadi.",
        "Очередь рендеринга приостановлена. Не удалось проверить свободное место на диске с рабочей папкой.",
        "Video işleme kuyruğu duraklatıldı. Çalışma klasörünün bulunduğu sürücüdeki boş alan ölçülemedi.",
        "La cola de renderizado está en pausa. No se pudo comprobar el espacio libre en la unidad de la carpeta de trabajo.",
        "A fila de renderização está pausada. Não foi possível verificar o espaço livre na unidade da pasta de trabalho.",
        "Die Renderwarteschlange pausiert. Der freie Speicherplatz auf dem Laufwerk des Arbeitsordners konnte nicht geprüft werden.",
        "La file de rendu est en pause. Impossible de vérifier l’espace libre sur le disque du dossier de travail.",
    ),
    "disk_ready": (
        "The work drive has enough free space. The agent can claim render jobs again.",
        "Ish diskida bo‘sh joy yetarli. Agent video ishlarini yana navbatdan olishi mumkin.",
        "На рабочем диске достаточно места. Агент снова может брать задания на рендеринг.",
        "Çalışma sürücüsünde yeterli alan var. Aracı video işleme görevlerini yeniden alabilir.",
        "Hay espacio suficiente en la unidad de trabajo. El agente puede volver a tomar trabajos de renderizado.",
        "A unidade de trabalho tem espaço suficiente. O agente pode voltar a aceitar tarefas de renderização.",
        "Auf dem Arbeitslaufwerk ist genug Platz. Der Agent kann wieder Renderaufträge annehmen.",
        "Le disque de travail dispose de suffisamment d’espace. L’agent peut reprendre les tâches de rendu.",
    ),
    "preflight_help": (
        "check rendering prerequisites (GPU, FFmpeg NVENC, CS2, HLAE, disk, API), then exit",
        "render talablarini (GPU, FFmpeg NVENC, CS2, HLAE, disk, API) tekshirish va chiqish",
        "проверить условия рендеринга (GPU, FFmpeg NVENC, CS2, HLAE, диск, API) и выйти",
        "işleme gereksinimlerini (GPU, FFmpeg NVENC, CS2, HLAE, disk, API) denetle ve çık",
        "comprobar los requisitos de renderizado (GPU, FFmpeg NVENC, CS2, HLAE, disco, API) y salir",
        "verificar os requisitos de renderização (GPU, FFmpeg NVENC, CS2, HLAE, disco, API) e sair",
        "Render-Voraussetzungen (GPU, FFmpeg NVENC, CS2, HLAE, Speicherplatz, API) prüfen und beenden",
        "vérifier les prérequis du rendu (GPU, FFmpeg NVENC, CS2, HLAE, disque, API), puis quitter",
    ),
    "stats_help": (
        "print time and cost per clip from the local job log, then exit",
        "mahalliy jurnaldagi har klip vaqti va narxini ko‘rsatish va chiqish",
        "вывести время и стоимость клипов из локального журнала и выйти",
        "yerel iş günlüğünden klip başına süreyi ve maliyeti yazdır ve çık",
        "mostrar el tiempo y coste por vídeo del registro local y salir",
        "mostrar o tempo e custo de cada clipe no registro local e sair",
        "Zeit und Kosten pro Clip aus dem lokalen Auftragsprotokoll ausgeben und beenden",
        "afficher la durée et le coût par clip du journal local, puis quitter",
    ),
    "hourly_help": (
        "with --stats: machine cost per hour in USD",
        "--stats bilan: kompyuterning bir soatlik narxi, USD",
        "с --stats: стоимость работы компьютера за час в USD",
        "--stats ile: makinenin saatlik maliyeti (USD)",
        "con --stats: coste del equipo por hora en USD",
        "com --stats: custo por hora da máquina em USD",
        "mit --stats: Rechnerkosten pro Stunde in USD",
        "avec --stats : coût horaire de la machine en USD",
    ),
    "utilisation_help": (
        "with --stats: portion of each hour spent rendering (0–1)",
        "--stats bilan: soatning renderga sarflangan ulushi (0–1)",
        "с --stats: доля часа, затраченная на рендеринг (0–1)",
        "--stats ile: her saatin işlemeye ayrılan payı (0–1)",
        "con --stats: fracción de cada hora dedicada al renderizado (0–1)",
        "com --stats: fração de cada hora dedicada à renderização (0–1)",
        "mit --stats: Anteil jeder Stunde für das Rendern (0–1)",
        "avec --stats : part de chaque heure consacrée au rendu (0–1)",
    ),
    "version": ("version", "versiya", "версия", "sürüm", "versión", "versão", "Version", "version"),
    "linked": ("linked", "ulangan", "привязка", "bağlı", "vinculado", "vinculado", "verknüpft", "associé"),
    "protection": (
        "token protection", "token himoyasi", "защита токена", "belirteç koruması",
        "protección del token", "proteção do token", "Tokenschutz", "protection du jeton",
    ),
    "dpapi": (
        "Windows DPAPI (bound to this Windows user)",
        "Windows DPAPI (shu Windows foydalanuvchisiga bog‘langan)",
        "Windows DPAPI (привязано к этому пользователю Windows)",
        "Windows DPAPI (bu Windows kullanıcısına bağlı)",
        "Windows DPAPI (vinculado a este usuario de Windows)",
        "Windows DPAPI (vinculado a este usuário do Windows)",
        "Windows DPAPI (an diesen Windows-Benutzer gebunden)",
        "Windows DPAPI (lié à cet utilisateur Windows)",
    ),
    "owner_only": (
        "owner-only file permissions (0600)",
        "faylga faqat egasi kira oladi (0600)",
        "доступ к файлу только у владельца (0600)",
        "dosya izinleri yalnızca sahibine açık (0600)",
        "permisos de archivo solo para el propietario (0600)",
        "permissões do arquivo restritas ao proprietário (0600)",
        "Dateizugriff nur für den Eigentümer (0600)",
        "accès au fichier réservé au propriétaire (0600)",
    ),
    "autostart": (
        "auto-start", "avtomatik ishga tushirish", "автозапуск", "otomatik başlatma",
        "inicio automático", "inicialização automática", "Autostart", "démarrage automatique",
    ),
    "yes": ("yes", "ha", "да", "evet", "sí", "sim", "ja", "oui"),
    "no": ("no", "yo‘q", "нет", "hayır", "no", "não", "nein", "non"),
    "on": ("on", "yoqilgan", "включён", "açık", "activado", "ativa", "ein", "activé"),
    "off": ("off", "o‘chiq", "выключен", "kapalı", "desactivado", "inativa", "aus", "désactivé"),
    "installed": (
        "auto-start installed: {where}", "avtomatik ishga tushirish qo‘shildi: {where}",
        "автозапуск настроен: {where}", "otomatik başlatma kuruldu: {where}",
        "inicio automático instalado: {where}", "inicialização automática instalada: {where}",
        "Autostart eingerichtet: {where}", "démarrage automatique installé : {where}",
    ),
    "removed": (
        "auto-start removed", "avtomatik ishga tushirish olib tashlandi", "автозапуск удалён", "otomatik başlatma kaldırıldı",
        "inicio automático eliminado", "inicialização automática removida", "Autostart entfernt", "démarrage automatique supprimé",
    ),
    "not_installed": (
        "auto-start was not installed", "avtomatik ishga tushirish avval sozlanmagan",
        "автозапуск не был настроен", "otomatik başlatma zaten kurulu değildi",
        "el inicio automático no estaba instalado", "a inicialização automática não estava instalada",
        "Autostart war nicht eingerichtet", "le démarrage automatique n’était pas installé",
    ),
    "link": (
        "To link this computer, open {url} and enter the code:  {code}",
        "Kompyuterni ulash uchun {url} sahifasini oching va kodni kiriting:  {code}",
        "Чтобы привязать компьютер, откройте {url} и введите код:  {code}",
        "Bu bilgisayarı bağlamak için {url} adresini aç ve kodu gir:  {code}",
        "Para vincular este equipo, abre {url} e introduce el código:  {code}",
        "Para vincular este computador, abra {url} e digite o código:  {code}",
        "Zum Verknüpfen dieses Computers {url} öffnen und den Code eingeben:  {code}",
        "Pour associer cet ordinateur, ouvrez {url} et saisissez le code :  {code}",
    ),
    "link_console": (
        "Open the DemoLens Agent console to link this computer.",
        "Kompyuterni ulash uchun DemoLens Agent konsolini oching.",
        "Откройте консоль DemoLens Agent, чтобы привязать компьютер.",
        "Bu bilgisayarı bağlamak için DemoLens Agent konsolunu aç.",
        "Abre la consola de DemoLens Agent para vincular este equipo.",
        "Abra o console do DemoLens Agent para vincular este computador.",
        "Zum Verknüpfen dieses Computers die Konsole des DemoLens-Agenten öffnen.",
        "Ouvrez la console de DemoLens Agent pour associer cet ordinateur.",
    ),
    "link_done": (
        "device linked", "qurilma ulandi", "устройство привязано", "cihaz bağlandı",
        "dispositivo vinculado", "dispositivo vinculado", "Gerät verknüpft", "appareil associé",
    ),
    "link_expired": (
        "Device approval expired. Start the agent again for a new code.",
        "Qurilmani tasdiqlash vaqti tugadi. Yangi kod uchun agentni qayta ishga tushiring.",
        "Время подтверждения устройства истекло. Перезапустите агент для получения нового кода.",
        "Cihaz onayının süresi doldu. Yeni bir kod için aracıyı yeniden başlat.",
        "La aprobación del dispositivo caducó. Reinicia el agente para obtener otro código.",
        "A aprovação do dispositivo expirou. Reinicie o agente para receber um novo código.",
        "Gerätebestätigung abgelaufen. Agenten für einen neuen Code erneut starten.",
        "Le délai d’association a expiré. Relancez l’agent pour obtenir un nouveau code.",
    ),
    "relink": (
        "The device session could not be refreshed. Restart the agent to link it again.",
        "Qurilma sessiyasini yangilab bo‘lmadi. Qayta ulash uchun agentni qayta ishga tushiring.",
        "Не удалось обновить сеанс устройства. Перезапустите агент, чтобы привязать устройство заново.",
        "Cihaz oturumu yenilenemedi. Yeniden bağlamak için ajanı yeniden başlatın.",
        "No se pudo renovar la sesión del dispositivo. Reinicia el agente para volver a vincularlo.",
        "Não foi possível renovar a sessão do dispositivo. Reinicie o agente para vinculá-lo novamente.",
        "Die Gerätesitzung konnte nicht erneuert werden. Starte den Agenten neu, um das Gerät erneut zu verknüpfen.",
        "La session de l’appareil n’a pas pu être renouvelée. Redémarrez l’agent pour associer l’appareil de nouveau.",
    ),
}

_LOCALE_TAG = re.compile(r"([a-z]{2})(?:[-_][a-zA-Z0-9]{2,8})*(?:\.[A-Za-z0-9_-]+)?(?:@[A-Za-z0-9_-]+)?", re.ASCII)


def normalize(value: str) -> str:
    match = _LOCALE_TAG.fullmatch(value.strip().lower())
    return match[1] if match and match[1] in LANGUAGES else "en"


def system_language() -> str:
    if sys.platform == "win32":
        import ctypes

        # The Windows UI language can differ from the user's regional format.
        try:
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            tag = locale.windows_locale.get(lang_id)
            if tag:
                return tag
        except (AttributeError, OSError):
            pass
    for key in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if value := os.environ.get(key):
            return value
    return locale.getlocale()[0] or "en"


def select_language(explicit: str | None) -> str:
    if explicit is not None:
        return normalize(explicit)
    configured = os.environ.get("DEMOLENS_LANG")
    return normalize(configured or system_language())


def message(lang: str, key: str, **values: str) -> str:
    return _TEXT[key][LANGUAGES.index(lang)].format(**values)
