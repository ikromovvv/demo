"""Weekly summary email (spec §5.10). Strictly opt-in (`weekly_digest`, needs a verified address), once a week on Monday morning in
the user's own time zone, only for people who played, never marketing. The numbers come from the user's own analysed matches."""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone

from .emails import delivery_available, notification_language

log = logging.getLogger(__name__)
SEND_WEEKDAY, SEND_FROM_HOUR = 0, 9  # Monday, 09:00 local; a later hour that day still counts if the worker was down
MIN_GAP = timedelta(days=6)
SPANISH_DECIMAL_DOT = frozenset("419 BR BZ CU DO GT HN MX NI PA PE PR SV US".split())

TEXT = {
    "en": {
        "subject": "Your DemoLens week: {n} match(es)",
        "head": "Your week in DemoLens ({a} - {b})",
        "line": "Matches analysed: {n}\nAverage rating: {rating}{delta}\nK/D: {kd}   ADR: {adr}   Headshots: {hs}%",
        "delta": " ({sign}{d} vs the week before)",
        "best": "Best match: {map}, rating {rating} ({kills}/{deaths}): {url}",
        "worst": "Toughest match: {map}, rating {rating} ({kills}/{deaths}): {url}",
        "off": "You get this weekly summary because you turned it on. Turn it off in Settings:",
        "cta": "Open DemoLens",
    },
    "uz": {
        "subject": "DemoLens haftangiz: {n} ta match",
        "head": "DemoLens'dagi haftangiz ({a} - {b})",
        "line": "Tahlil qilingan matchlar: {n}\nOʻrtacha reyting: {rating}{delta}\nK/D: {kd}   ADR: {adr}   Headshot: {hs}%",
        "delta": " (oldingi haftaga nisbatan {sign}{d})",
        "best": "Eng yaxshi match: {map}, reyting {rating} ({kills}/{deaths}): {url}",
        "worst": "Eng qiyin match: {map}, reyting {rating} ({kills}/{deaths}): {url}",
        "off": "Bu haftalik xulosani oʻzingiz yoqqaningiz uchun olasiz. Oʻchirish uchun Sozlamalar:",
        "cta": "DemoLens'ni ochish",
    },
    "ru": {
        "subject": "Ваша неделя в DemoLens. Матчей: {n}",
        "head": "Ваша неделя в DemoLens ({a} — {b})",
        "line": "Проанализировано матчей: {n}\nСредний рейтинг: {rating}{delta}\nK/D: {kd}   ADR: {adr}   Попадания в голову: {hs}%",
        "delta": " ({sign}{d} к предыдущей неделе)",
        "best": "Лучший матч: {map}, рейтинг {rating} ({kills}/{deaths}): {url}",
        "worst": "Самый сложный матч: {map}, рейтинг {rating} ({kills}/{deaths}): {url}",
        "off": "Вы получили эту сводку, потому что включили еженедельную рассылку. Отключить её можно в настройках:",
        "cta": "Открыть DemoLens",
    },
    "tr": {
        "subject": "DemoLens haftanız: {n} maç",
        "head": "DemoLens haftanız ({a} – {b})",
        "line": "Analiz edilen maç: {n}\nOrtalama puan: {rating}{delta}\nK/D: {kd}   ADR: {adr}   Kafa vuruşu: %{hs}",
        "delta": " (önceki haftaya göre {sign}{d})",
        "best": "En iyi maç: {map}, puan {rating} ({kills}/{deaths}): {url}",
        "worst": "En zorlu maç: {map}, puan {rating} ({kills}/{deaths}): {url}",
        "off": "Haftalık özeti etkinleştirdiğiniz için bu e-postayı alıyorsunuz. Özeti Ayarlar'dan kapatabilirsiniz:",
        "cta": "DemoLens'i aç",
    },
    "es": {
        "subject": "Tu semana en DemoLens · Partidas: {n}",
        "head": "Tu semana en DemoLens ({a} – {b})",
        "line": "Partidas analizadas: {n}\nValoración media: {rating}{delta}\nK/D: {kd}   ADR: {adr}   Disparos a la cabeza: {hs} %",
        "delta": " ({sign}{d} respecto a la semana anterior)",
        "best": "Mejor partida: {map}, valoración {rating} ({kills}/{deaths}): {url}",
        "worst": "Partida más difícil: {map}, valoración {rating} ({kills}/{deaths}): {url}",
        "off": "Recibes este resumen semanal porque lo activaste. Puedes desactivarlo en Ajustes:",
        "cta": "Abrir DemoLens",
    },
    "pt": {
        "subject": "Sua semana no DemoLens · Partidas: {n}",
        "head": "Sua semana no DemoLens ({a} – {b})",
        "line": "Partidas analisadas: {n}\nNota média: {rating}{delta}\nK/D: {kd}   ADR: {adr}   Tiros na cabeça: {hs}%",
        "delta": " ({sign}{d} em relação à semana anterior)",
        "best": "Melhor partida: {map}, nota {rating} ({kills}/{deaths}): {url}",
        "worst": "Partida mais difícil: {map}, nota {rating} ({kills}/{deaths}): {url}",
        "off": "Você recebe este resumo porque o ativou. Desative-o nas configurações:",
        "cta": "Abrir DemoLens",
    },
    "de": {
        "subject": "Deine Woche in DemoLens · Matches: {n}",
        "head": "Deine Woche in DemoLens ({a} – {b})",
        "line": "Analysierte Matches: {n}\nDurchschnittliches Rating: {rating}{delta}\nK/D: {kd}   ADR: {adr}   Kopftreffer: {hs} %",
        "delta": " ({sign}{d} gegenüber der Vorwoche)",
        "best": "Bestes Match: {map}, Rating {rating} ({kills}/{deaths}): {url}",
        "worst": "Schwierigstes Match: {map}, Rating {rating} ({kills}/{deaths}): {url}",
        "off": "Du erhältst diesen Wochenbericht, weil du ihn aktiviert hast. Du kannst ihn in den Einstellungen deaktivieren:",
        "cta": "DemoLens öffnen",
    },
    "fr": {
        "subject": "Votre semaine dans DemoLens · Matchs : {n}",
        "head": "Votre semaine dans DemoLens ({a} – {b})",
        "line": "Matchs analysés : {n}\nNote moyenne : {rating}{delta}\nK/D : {kd}   ADR : {adr}   Tirs à la tête : {hs} %",
        "delta": " ({sign}{d} par rapport à la semaine précédente)",
        "best": "Meilleur match : {map}, note {rating} ({kills}/{deaths}) : {url}",
        "worst": "Match le plus difficile : {map}, note {rating} ({kills}/{deaths}) : {url}",
        "off": "Vous recevez ce récapitulatif parce que vous l’avez activé. Désactivez-le dans les paramètres :",
        "cta": "Ouvrir DemoLens",
    },
}


def _rows(user, start, end):
    from matches.models import PlayerMatchStat

    me = Q(user=user) | (Q(steamid=user.steam_id) if user.steam_id else Q(pk__in=[]))
    return PlayerMatchStat.objects.filter(me, match__demo__uploads__user=user, match__created_at__gte=start, match__created_at__lt=end).distinct()


def summary(user, now=None) -> dict | None:
    """Stats for the last 7 days (and the average rating of the 7 before, for the change). None when the user played nothing."""
    now = now or timezone.now()
    week, before = now - timedelta(days=7), now - timedelta(days=14)
    rows = _rows(user, week, now)
    a = rows.aggregate(n=Count("id"), kills=Sum("kills"), deaths=Sum("deaths"), rounds=Sum("rounds"), dmg=Sum("damage"), hs=Sum("headshot_kills"), rating=Avg("rating"))
    if not a["n"]:
        return None
    prev = _rows(user, before, week).aggregate(r=Avg("rating"))["r"]
    ordered = list(rows.exclude(rating=None).select_related("match").order_by("rating"))
    pick = lambda s: {"match": s.match_id, "map": s.match.map_name.replace("de_", ""), "rating": round(s.rating, 2), "kills": s.kills, "deaths": s.deaths}  # noqa: E731
    return {
        "n": a["n"], "rating": round(a["rating"], 2) if a["rating"] is not None else None,
        "delta": round(a["rating"] - prev, 2) if a["rating"] is not None and prev is not None else None,
        "kd": round(a["kills"] / max(a["deaths"], 1), 2), "adr": round(a["dmg"] / a["rounds"], 1) if a["rounds"] else 0,
        "hs": round(100 * a["hs"] / a["kills"]) if a["kills"] else 0,
        "best": pick(ordered[-1]) if ordered else None, "worst": pick(ordered[0]) if len(ordered) > 1 else None,
        "from": week, "to": now,
    }


def _digest_zone(user):
    if user.timezone_auto:
        return UTC
    try:
        return ZoneInfo(user.timezone or "UTC")
    except (ValueError, ZoneInfoNotFoundError):
        return UTC


def render(user, s: dict) -> tuple[str, str]:
    lang = notification_language(user.language)
    t = TEXT[lang]
    base = settings.FRONTEND_URL.rstrip("/")
    zone = _digest_zone(user)
    # The account's explicit region takes precedence over a region in the saved language tag.
    region = (user.region or (user.language or "").partition("-")[2]).upper()
    uses_decimal_comma = (
        lang in {"ru", "tr", "pt", "fr"}
        or (lang == "es" and region not in SPANISH_DECIMAL_DOT)
        or (lang == "de" and region not in {"CH", "LI"})
    )

    def date(value):
        local = value.astimezone(zone).date()
        if lang == "es":
            if region == "CL":
                return local.strftime("%d-%m-%Y")
            if region in {"PA", "PR"}:
                return local.strftime("%m/%d/%Y")
            return f"{local.day}/{local.month}/{local.year}"
        if lang == "de":
            return f"{local.day}.{local.month}.{local.year}"
        if lang == "fr":
            if region == "CA":
                return local.isoformat()
            if region == "CH":
                return local.strftime("%d.%m.%Y")
        if lang in {"pt", "fr"}:
            return local.strftime("%d/%m/%Y")
        # Russian and Turkish use day.month.year with numeric components.
        return local.strftime("%d.%m.%Y") if lang in {"ru", "tr"} else local.isoformat()

    def number(value):
        return str(value).replace(".", ",") if uses_decimal_comma else str(value)

    delta = ""
    if s["delta"] is not None:
        delta = t["delta"].format(sign="+" if s["delta"] >= 0 else "-", d=number(abs(s["delta"])))
    lines = [
        t["head"].format(a=date(s["from"]), b=date(s["to"])),
        "",
        t["line"].format(n=s["n"], rating=number(s["rating"]) if s["rating"] is not None else "-",
                         delta=delta, kd=number(s["kd"]), adr=number(s["adr"]), hs=s["hs"]),
    ]
    for key in ("best", "worst"):
        m = s[key]
        if m:
            lines += ["", t[key].format(map=m["map"], rating=number(m["rating"]), kills=m["kills"],
                                         deaths=m["deaths"], url=f"{base}/matches/{m['match']}")]
    lines += ["", f"{t['cta']}: {base}/dashboard", "", "--", f"{t['off']} {base}/settings#notifications", ""]
    return t["subject"].format(n=s["n"]), "\n".join(lines)


def due(user, now=None) -> bool:
    """Monday (or later that day) in the user's time zone, and not already sent in the last 6 days."""
    now = now or timezone.now()
    local = now.astimezone(_digest_zone(user))
    if local.weekday() != SEND_WEEKDAY or local.hour < SEND_FROM_HOUR:
        return False
    return user.last_digest_at is None or now - user.last_digest_at >= MIN_GAP


def send_due(now=None) -> int:
    """Called hourly by Celery beat; returns how many emails went out. One user's failure never stops the others."""
    from .models import User

    if not delivery_available():
        return 0
    now = now or timezone.now()
    sent = 0
    for u in User.objects.filter(weekly_digest=True, email_verified=True, is_active=True).exclude(email__isnull=True).exclude(email=""):
        try:
            if not due(u, now):
                continue
            s = summary(u, now)
            if s:
                subject, body = render(u, s)
                if not send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [u.email], fail_silently=False):
                    continue
                sent += 1
            User.objects.filter(pk=u.pk).update(last_digest_at=now)  # skip the next run even when there was nothing to summarize
        except Exception:  # noqa: BLE001
            log.warning("weekly digest failed for user %s", u.pk)
    return sent
