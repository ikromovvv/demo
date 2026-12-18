"""Email as a notification channel (spec §5.10). Strictly opt-in (`email_notifications`, off by default), only to the account's own
address, never marketing, at most MAX_PER_HOUR a user. A failure to send never fails the event that caused it.
Text is rendered here in the user's language from the same kind + parameters the in-app bell uses."""
from __future__ import annotations

import logging
import re

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from rest_framework.exceptions import APIException

log = logging.getLogger(__name__)
MAX_PER_HOUR = 10


def delivery_available() -> bool:
    """A development sink must not receive account secrets or count as a delivery."""
    if settings.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend":
        return bool(settings.EMAIL_HOST.strip())
    return settings.EMAIL_BACKEND not in {
        "django.core.mail.backends.console.EmailBackend",
        "django.core.mail.backends.dummy.EmailBackend",
        "django.core.mail.backends.filebased.EmailBackend",
    }


class EmailUnavailable(APIException):
    status_code = 503
    default_detail = {"code": "email_unavailable", "detail": "Email delivery is not configured on this server."}


def require_delivery():
    if not delivery_available():
        raise EmailUnavailable()

TEXT = {
    "en": {
        "analysis_done": "Your {map} match has been analysed.",
        "highlight": "{label} found in round {round} of your {map} match.",
        "video_ready": "Your clip ({map}) is ready.",
        "video_failed": "Your clip ({map}) could not be rendered; credits were refunded.",
        "team_invite": "You were invited to join {team} as {role}.",
        "friend_request": "{who} sent you a friend request.",
        "demo_expiring": "{n} of your raw demo files will be removed after {date}. Your analysis, stats and replay stay; re-analysis and new clips need the file (upload it again to restore it).",
        "tournament_start": "The tournament {name} has started: your bracket is ready.",
        "tournament_end": "The tournament {name} is over. Winner: {winner}.",
        "pro_ended": "Your Pro period has ended. Your data is kept; new uploads follow the Free limits. You can extend Pro on the Pro page.",
        "ticket_reply": "Support answered your ticket \"{subject}\". Open it to read the reply.",
        "new_login": "New sign-in to your account from {device} (IP {ip}). If this was not you, sign out other sessions and change your password in Settings.",
        "appeal_accepted": "Your appeal for the {map} match was accepted: the match was cleared.",
        "appeal_rejected": "Your appeal for the {map} match was reviewed and not accepted. Open the match to read the reviewer's note.",
        "_open": "Open in DemoLens", "_off": "You get this because email notifications are on. Turn them off or choose events in Settings:",
        "_subject": "DemoLens: {text}",
    },
    "uz": {
        "analysis_done": "{map} matchingiz tahlil qilindi.",
        "highlight": "{map} matchingizning {round}-raundida {label} topildi.",
        "video_ready": "Klipingiz ({map}) tayyor.",
        "video_failed": "Klipingizni ({map}) yozib bo'lmadi; kreditlar qaytarildi.",
        "team_invite": "Sizni {team} jamoasiga {role} sifatida taklif qilishdi.",
        "friend_request": "{who} sizga do'stlik so'rovi yubordi.",
        "demo_expiring": "{n} ta xom demo faylingiz {date} dan keyin o'chiriladi. Tahlil, statistika va replay qoladi; qayta tahlil va yangi klip uchun fayl kerak (qayta yuklasangiz tiklanadi).",
        "tournament_start": "{name} turniri boshlandi: setkangiz tayyor.",
        "tournament_end": "{name} turniri tugadi. G'olib: {winner}.",
        "pro_ended": "Pro davringiz tugadi. Maʼlumotlaringiz saqlanadi; yangi yuklashlar Bepul tarif chegarasiga mos boʻladi. Pro ni Pro sahifasida uzaytirishingiz mumkin.",
        "ticket_reply": "Qoʻllab-quvvatlash \"{subject}\" tiketingizga javob berdi. Javobni oʻqish uchun tiketni oching.",
        "new_login": "Akkauntingizga yangi qurilmadan kirildi: {device} (IP {ip}). Bu siz boʻlmasangiz, Sozlamalarda boshqa seanslardan chiqing va parolni almashtiring.",
        "appeal_accepted": "{map} matchi boʻyicha arizangiz qabul qilindi: match tozalandi.",
        "appeal_rejected": "{map} matchi boʻyicha arizangiz koʻrib chiqildi, qabul qilinmadi. Tekshiruvchi izohini oʻqish uchun matchni oching.",
        "_open": "DemoLens'da ochish", "_off": "Bu xat email bildirishnomalari yoqilgani uchun keldi. Ularni o'chirish yoki voqealarni tanlash:",
        "_subject": "DemoLens: {text}",
    },
    "ru": {
        "analysis_done": "Анализ вашего матча на карте {map} завершён.",
        "highlight": "Лучший момент «{label}» в раунде {round} вашего матча на карте {map}.",
        "video_ready": "Ваш клип на карте {map} готов.",
        "video_failed": "Не удалось создать клип на карте {map}. Кредиты возвращены.",
        "team_invite": "Вас пригласили в команду {team}. Роль: {role}.",
        "friend_request": "У вас запрос в друзья от пользователя {who}.",
        "demo_expiring": "После {date} будут удалены исходные файлы демо: {n}. Анализ, статистика и повторы сохранятся. Для повторного анализа или создания клипов загрузите исходные файлы заново.",
        "tournament_start": "Турнир «{name}» начался. Ваша турнирная сетка готова.",
        "tournament_end": "Турнир «{name}» завершён. Победитель: {winner}.",
        "pro_ended": "Срок подписки Pro истёк. Ваши данные сохранены. Для новых загрузок действуют лимиты бесплатного тарифа. Продлить подписку можно на странице Pro.",
        "ticket_reply": "Служба поддержки ответила на обращение «{subject}». Откройте обращение, чтобы прочитать ответ.",
        "new_login": "В ваш аккаунт вошли с устройства {device} (IP {ip}). Если это были не вы, завершите другие сеансы и смените пароль в настройках.",
        "appeal_accepted": "Ваша апелляция по матчу на карте {map} принята. Отметка с матча снята.",
        "appeal_rejected": "Ваша апелляция по матчу на карте {map} рассмотрена и отклонена. Откройте матч, чтобы прочитать комментарий проверяющего.",
        "_open": "Открыть в DemoLens",
        "_off": "Вы получили это письмо, потому что включили уведомления по электронной почте. Отключить их или выбрать события можно в настройках:",
        "_subject": "DemoLens: {text}",
    },
    "tr": {
        "analysis_done": "{map} haritasındaki maçınız analiz edildi.",
        "highlight": "{map} haritasındaki maçınızın {round}. raundunda öne çıkan an: {label}.",
        "video_ready": "{map} haritasındaki klibiniz hazır.",
        "video_failed": "{map} haritasındaki klibiniz oluşturulamadı. Kredileriniz iade edildi.",
        "team_invite": "{team} takımına davet edildiniz. Rol: {role}.",
        "friend_request": "{who} size arkadaşlık isteği gönderdi.",
        "demo_expiring": "{n} ham demo dosyanız {date} tarihinden sonra kaldırılacak. Analiz, istatistik ve tekrar verileriniz saklanır. Yeniden analiz veya yeni klip için dosyayı tekrar yükleyin.",
        "tournament_start": "{name} turnuvası başladı. Eşleşmeleriniz hazır.",
        "tournament_end": "{name} turnuvası sona erdi. Kazanan: {winner}.",
        "pro_ended": "Pro aboneliğiniz sona erdi. Verileriniz saklanır. Yeni yüklemelerde Ücretsiz planın sınırları geçerlidir. Aboneliğinizi Pro sayfasından uzatabilirsiniz.",
        "ticket_reply": "Destek ekibi “{subject}” başlıklı talebinize yanıt verdi. Yanıtı okumak için talebi açın.",
        "new_login": "Hesabınıza {device} cihazından giriş yapıldı (IP: {ip}). Bu giriş size ait değilse Ayarlar'dan diğer oturumları kapatın ve parolanızı değiştirin.",
        "appeal_accepted": "{map} haritasındaki maçla ilgili itirazınız kabul edildi. Maçtaki işaret kaldırıldı.",
        "appeal_rejected": "{map} haritasındaki maçla ilgili itirazınız incelendi ve reddedildi. İnceleme notunu okumak için maçı açın.",
        "_open": "DemoLens'te aç",
        "_off": "E-posta bildirimleri açık olduğu için bu mesajı alıyorsunuz. Bildirimleri kapatmak veya olayları seçmek için Ayarlar'ı açın:",
        "_subject": "DemoLens: {text}",
    },
    "es": {
        "analysis_done": "Se completó el análisis de tu partida en {map}.",
        "highlight": "Se detectó «{label}» en la ronda {round} de tu partida en {map}.",
        "video_ready": "Tu clip de {map} está listo.",
        "video_failed": "No se pudo renderizar tu clip de {map}. Se devolvieron tus créditos.",
        "team_invite": "Te invitaron al equipo {team} con el rol {role}.",
        "friend_request": "{who} te envió una solicitud de amistad.",
        "demo_expiring": "Se eliminarán {n} de tus archivos originales de demo después del {date}. Se conservarán el análisis, las estadísticas y las repeticiones. Vuelve a subir el archivo para analizar la partida otra vez o crear clips nuevos.",
        "tournament_start": "El torneo {name} ya empezó. Tu cuadro del torneo está listo.",
        "tournament_end": "Terminó el torneo {name}. Ganador: {winner}.",
        "pro_ended": "Tu suscripción Pro terminó. Tus datos se conservan. Las nuevas cargas se ajustan a los límites del plan gratuito. Puedes renovar tu suscripción desde la página de Pro.",
        "ticket_reply": "El equipo de soporte respondió a tu solicitud «{subject}». Ábrela para leer la respuesta.",
        "new_login": "Se inició sesión en tu cuenta desde {device} (IP: {ip}). Si no fuiste tú, cierra las demás sesiones y cambia tu contraseña desde Ajustes.",
        "appeal_accepted": "Se aceptó tu apelación sobre la partida en {map}. Se retiró la marca de la partida.",
        "appeal_rejected": "Se revisó y se rechazó tu apelación sobre la partida en {map}. Abre la partida para leer la nota de revisión.",
        "_open": "Abrir en DemoLens",
        "_off": "Recibes este mensaje porque activaste las notificaciones por correo. Puedes desactivarlas o elegir qué eventos te interesa recibir en Ajustes:",
        "_subject": "DemoLens: {text}",
    },
    "pt": {
        "analysis_done": "Sua partida em {map} foi analisada.",
        "highlight": "{label} na rodada {round} da sua partida em {map}.",
        "video_ready": "Seu clipe de {map} está pronto.",
        "video_failed": "Não foi possível renderizar seu clipe de {map}. Os créditos foram devolvidos.",
        "team_invite": "Você recebeu um convite para entrar em {team} como {role}.",
        "friend_request": "{who} enviou um pedido de amizade.",
        "demo_expiring": "Arquivos brutos de demo a remover após {date}: {n}. A análise, as estatísticas e o replay ficam disponíveis. Para refazer a análise ou criar clipes, envie o arquivo novamente.",
        "tournament_start": "O torneio {name} começou. Sua chave está pronta.",
        "tournament_end": "O torneio {name} terminou. Vencedor: {winner}.",
        "pro_ended": "Seu período Pro terminou. Seus dados ficam disponíveis. Novos envios seguem os limites do plano Grátis. Renove na página do Pro.",
        "ticket_reply": "O suporte respondeu ao seu chamado «{subject}». Abra o chamado para ler a resposta.",
        "new_login": "Novo login na sua conta de {device} (IP {ip}). Se não foi você, encerre as outras sessões e altere sua senha nas configurações.",
        "appeal_accepted": "Seu recurso da partida em {map} foi aceito e a partida foi liberada.",
        "appeal_rejected": "Seu recurso da partida em {map} foi revisado e rejeitado. Abra a partida para ler a observação do revisor.",
        "_open": "Abrir no DemoLens",
        "_off": "Você recebeu esta mensagem porque ativou notificações por e-mail. Desative-as ou selecione eventos nas configurações:",
        "_subject": "DemoLens: {text}",
    },
    "de": {
        "analysis_done": "Dein Match auf {map} wurde analysiert.",
        "highlight": "{label} in Runde {round} deines Matches auf {map} entdeckt.",
        "video_ready": "Dein Clip von {map} ist fertig.",
        "video_failed": "Dein Clip von {map} konnte nicht gerendert werden. Die Credits wurden erstattet.",
        "team_invite": "Du wurdest als {role} zu {team} eingeladen.",
        "friend_request": "{who} hat dir eine Freundschaftsanfrage geschickt.",
        "demo_expiring": "Nach dem {date} werden {n} deiner unbearbeiteten Demo-Dateien entfernt. Analyse, Statistiken und Replay bleiben erhalten. Lade die Datei für eine neue Analyse oder neue Clips erneut hoch.",
        "tournament_start": "Das Turnier {name} hat begonnen. Dein Turnierbaum ist bereit.",
        "tournament_end": "Das Turnier {name} ist vorbei. Gewinner: {winner}.",
        "pro_ended": "Dein Pro-Zeitraum ist abgelaufen. Deine Daten bleiben erhalten. Für neue Uploads gelten die Limits des Gratis-Tarifs. Du kannst Pro auf der Pro-Seite verlängern.",
        "ticket_reply": "Der Support hat auf deine Anfrage „{subject}“ geantwortet. Öffne sie, um die Antwort zu lesen.",
        "new_login": "Neue Anmeldung bei deinem Konto über {device} (IP {ip}). Warst du das nicht, melde andere Sitzungen ab und ändere dein Passwort in den Einstellungen.",
        "appeal_accepted": "Dein Einspruch zum Match auf {map} wurde angenommen und das Match freigegeben.",
        "appeal_rejected": "Dein Einspruch zum Match auf {map} wurde geprüft und abgelehnt. Öffne das Match für die Begründung.",
        "_open": "In DemoLens öffnen",
        "_off": "Du erhältst diese Nachricht, weil du E-Mail-Benachrichtigungen aktiviert hast. Du kannst sie in den Einstellungen deaktivieren oder Ereignisse auswählen:",
        "_subject": "DemoLens: {text}",
    },
    "fr": {
        "analysis_done": "Votre match sur {map} a été analysé.",
        "highlight": "{label} détecté à la manche {round} de votre match sur {map}.",
        "video_ready": "Votre clip sur {map} est prêt.",
        "video_failed": "Le rendu de votre clip sur {map} a échoué. Vos crédits ont été remboursés.",
        "team_invite": "Vous avez été invité à rejoindre {team} avec le rôle {role}.",
        "friend_request": "{who} vous a envoyé une demande d’amitié.",
        "demo_expiring": "Nombre de fichiers de démo bruts à supprimer après le {date} : {n}. Les analyses, statistiques et replays restent disponibles. Importez à nouveau le fichier pour relancer l’analyse ou créer des clips.",
        "tournament_start": "Le tournoi {name} a commencé. Votre tableau est prêt.",
        "tournament_end": "Le tournoi {name} est terminé. Vainqueur : {winner}.",
        "pro_ended": "Votre période Pro est terminée. Vos données sont conservées. Les nouveaux envois suivent les limites de l’offre gratuite. Vous pouvez prolonger votre accès sur la page Pro.",
        "ticket_reply": "L’assistance a répondu à votre demande « {subject} ». Ouvrez-la pour lire la réponse.",
        "new_login": "Nouvelle connexion à votre compte depuis {device} (IP {ip}). Si ce n’était pas vous, fermez les autres sessions et changez votre mot de passe dans les paramètres.",
        "appeal_accepted": "Votre recours pour le match sur {map} a été accepté et le match a été réintégré.",
        "appeal_rejected": "Votre recours pour le match sur {map} a été examiné et rejeté. Ouvrez le match pour lire le motif de la décision.",
        "_open": "Ouvrir dans DemoLens",
        "_off": "Vous recevez ce message parce que les notifications par e-mail sont activées. Désactivez-les ou choisissez les événements dans les paramètres :",
        "_subject": "DemoLens : {text}",
    },
}


def notification_language(code: object) -> str:
    """Resolve a supported base language from an account or Telegram locale."""
    if not isinstance(code, str) or not re.fullmatch(r"[a-z]{2}(?:-[a-z0-9]{2,8})*", code, re.ASCII | re.IGNORECASE):
        return "en"
    language = code.lower().split("-", 1)[0]
    return language if language in TEXT else "en"


class _Safe(dict):
    def __missing__(self, key):
        return ""


def text_for(user, kind: str, data: dict) -> str:
    """The notification's text in the user's language ("" for a kind without a template)."""
    t = TEXT[notification_language(user.language)]
    if kind not in t:
        return ""
    params = _Safe({k: str(v) for k, v in data.items()})
    params["map"] = str(data.get("map", "")).replace("de_", "")
    return t[kind].format_map(params)


def render(user, kind: str, data: dict, url: str) -> tuple[str, str] | None:
    t = TEXT[notification_language(user.language)]
    if kind not in t:
        return None
    params = _Safe({**{k: str(v) for k, v in data.items()}})
    params["map"] = str(data.get("map", "")).replace("de_", "")
    text = t[kind].format_map(params)
    base = settings.FRONTEND_URL.rstrip("/")
    link = f"{base}{url}" if url.startswith("/") else base  # in-app paths only, never an external link from event data
    body = f"{text}\n\n{t['_open']}: {link}\n\n--\n{t['_off']} {base}/settings#notifications\n"
    return t["_subject"].format(text=text), body


def send_for(user, n) -> bool:
    """Email this notification if the user opted in and has an address. Returns whether a message was sent."""
    if not user.email_notifications or not user.email or not user.email_verified or not user.is_active or not delivery_available():
        return False
    key = f"email-rate:{user.pk}"
    sent = cache.get(key, 0)
    if sent >= MAX_PER_HOUR:
        return False
    rendered = render(user, n.kind, n.data or {}, n.url or "")
    if not rendered:
        return False
    try:
        if not send_mail(rendered[0], rendered[1], settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=False):
            return False
    except Exception:  # noqa: BLE001
        log.warning("email notification failed for user %s", user.pk)
        return False
    cache.set(key, sent + 1, 3600)
    return True
