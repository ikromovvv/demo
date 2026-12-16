"""The signed-in user's FACEIT CS2 match history (FACEIT Data API), so the list can show matches
whose demo has not been imported yet. One cached call per user: the stats endpoint carries map,
score and K/D/A, so no per-match requests are needed."""

import hashlib
from datetime import datetime, timezone
import json
import logging
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request

import zstandard
from django.conf import settings
from django.core.cache import cache
from django.core.files import File
from django.db import IntegrityError, close_old_connections, transaction
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User

from .clips import AgentView
from .models import Demo, DemoUpload, Match, PlayerMatchStat
from .tasks import dispatch_demo

log = logging.getLogger(__name__)
MATCH_API = "https://open.faceit.com/data/v4/matches/"
CS2_MAGIC = b"PBDEMS2\x00"

BASE = "https://open.faceit.com/data/v4/players/"
TTL = 300


def _stats(faceit_id: str, limit: int = 100) -> list[dict]:
    q = urllib.parse.urlencode({"limit": limit})
    req = urllib.request.Request(f"{BASE}{urllib.parse.quote(faceit_id)}/games/cs2/stats?{q}",
                                 headers={"Authorization": f"Bearer {settings.FACEIT_API_KEY}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r).get("items", [])


def _num(v, cast=int, default=0):
    try:
        return cast(float(v))
    except (TypeError, ValueError):
        return default


def history(faceit_id: str) -> list[dict]:
    key = f"faceit-history:{faceit_id}"
    hit = cache.get(key)
    if hit is not None:
        return hit
    out = []
    for it in _stats(faceit_id):
        s = it.get("stats", {})
        score = [_num(x) for x in str(s.get("Score", "")).split("/")]
        if len(score) != 2 or not s.get("Match Id"):
            continue
        won = s.get("Result") == "1"
        # FACEIT's "Score" is faction1 / faction2, not mine / theirs: orient it by the result.
        score = sorted(score, reverse=won)
        out.append({
            "faceit_match_id": s["Match Id"], "map": s.get("Map", ""), "score": score,  # my team first
            "won": won, "kills": _num(s.get("Kills")), "deaths": _num(s.get("Deaths")),
            "assists": _num(s.get("Assists")), "adr": _num(s.get("ADR"), float, None),
            "finished_at": _num(s.get("Match Finished At")) // 1000,
        })
    cache.set(key, out, TTL)
    return out


def _state_key(user_id: int, match_id: str) -> str:
    return f"faceit-import:{user_id}:{match_id}"


def _api_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {settings.FACEIT_API_KEY}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def _demo_url(user, faceit_match_id: str) -> str:
    """The match's demo URL, only if the match is finished and the user played in it."""
    m = _api_json(MATCH_API + urllib.parse.quote(faceit_match_id))
    players = [p for f in (m.get("teams") or {}).values() for p in f.get("roster", [])]
    if not any(p.get("player_id") == user.faceit_id for p in players):
        raise ValidationError({"detail": "You did not play in this match."})
    urls = m.get("demo_url") or []
    host = urllib.parse.urlparse(urls[0]).hostname or "" if urls else ""
    if m.get("status") != "FINISHED" or not urls:
        raise ValidationError({"detail": "FACEIT has no demo for this match (yet, or it expired)."})
    if urllib.parse.urlparse(urls[0]).scheme != "https" or not host.endswith("faceit-cdn.net"):
        raise ValidationError({"detail": "Unexpected demo host."})
    return _signed(urls[0])


def _signed(resource_url: str) -> str:
    """FACEIT's demo_url is not downloadable as is: the Downloads API swaps it for a short-lived signed
    URL, but only for keys granted the downloads scope (FACEIT enables that on request)."""
    req = urllib.request.Request(
        "https://open.faceit.com/download/v2/demos/download", data=json.dumps({"resource_url": resource_url}).encode(),
        headers={"Authorization": f"Bearer {settings.FACEIT_API_KEY}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            body = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise ValidationError({"detail": "Automatic download needs FACEIT's Downloads API access for this server's API key. "
                                             "Upload the demo file manually for now.", "code": "downloads_scope"})
        raise ValidationError({"detail": f"FACEIT refused the download ({e.code})."})
    url = (body.get("payload") or {}).get("download_url") or body.get("download_url")
    if not url:
        raise ValidationError({"detail": "FACEIT returned no download link."})
    return url


def _download(url: str):
    """Stream the .dem.zst, decompress on the fly, hash it. Returns (temp file, sha256, size)."""
    limit = settings.DEMO_MAX_UPLOAD_BYTES
    tmp = tempfile.NamedTemporaryFile(suffix=".dem", delete=False)
    h, size = hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(urllib.request.Request(url), timeout=60) as r, \
                zstandard.ZstdDecompressor().stream_reader(r) as z:
            while chunk := z.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    raise ValueError("demo is larger than the upload limit")
                h.update(chunk)
                tmp.write(chunk)
        tmp.flush()
        tmp.seek(0)
        if tmp.read(8) != CS2_MAGIC:
            raise ValueError("downloaded file is not a CS2 demo")
        tmp.seek(0)
        return tmp, h.hexdigest(), size
    except Exception:
        tmp.close()
        import os
        os.unlink(tmp.name)
        raise


def _import(user_id: int, faceit_match_id: str, url: str):
    key = _state_key(user_id, faceit_match_id)
    try:
        close_old_connections()
        user = User.objects.get(pk=user_id)
        tmp, digest, size = _download(url)
        try:
            _ingest(tmp, digest, size, f"{faceit_match_id}.dem", [user])
        finally:
            import os
            tmp.close()
            os.unlink(tmp.name)
        cache.delete(key)
        cache.delete(f"faceit-history:{user.faceit_id}")
    except Exception as exc:
        log.warning("FACEIT import failed (%s)", type(exc).__name__)
        cache.set(key, "failed", 3600)
    finally:
        close_old_connections()


def _ingest(tmp, digest: str, size: int, name: str, users) -> Demo:
    """Store a decompressed demo (open temp file) once by sha256 and link it to `users`."""
    try:
        with transaction.atomic():
            demo, created = Demo.objects.get_or_create(
                sha256=digest, defaults={"original_name": name, "size_bytes": size, "source": Demo.Source.FACEIT,
                                         "file": File(tmp, name=name)})
    except IntegrityError:
        demo, created = Demo.objects.get(sha256=digest), False
    for u in users:
        DemoUpload.objects.get_or_create(user=u, demo=demo)
        cache.delete(f"faceit-history:{u.faceit_id}")
    if created or Demo.objects.filter(pk=demo.pk, status=Demo.Status.FAILED).update(status=Demo.Status.DOWNLOADED):
        dispatch_demo(demo.id)
        demo.refresh_from_db()
    return demo


class AgentDemoView(AgentView):
    """The user's PC agent hands over a FACEIT demo (.dem or .dem.zst) it found in the Downloads folder.
    It is linked to every DemoLens user who played in that match."""

    parser_classes = [MultiPartParser]

    def post(self, request):
        import os
        import re
        f = request.FILES.get("file")
        mid = str(request.data.get("faceit_match_id", ""))
        if f is None or not re.fullmatch(r"1-[0-9a-f-]{36}", mid):
            raise ValidationError({"detail": "file and a valid faceit_match_id are required."})
        try:
            m = _api_json(MATCH_API + urllib.parse.quote(mid))
        except Exception:
            raise ValidationError({"detail": "FACEIT is unavailable right now."})
        ids = [p.get("player_id") for t in (m.get("teams") or {}).values() for p in t.get("roster", [])]
        users = list(User.objects.filter(faceit_id__in=ids))
        if not users:
            raise ValidationError({"detail": "Nobody on this match has a DemoLens account."})
        if request.device and request.device.user not in users:  # a user's agent hands over only matches they played
            raise ValidationError({"detail": "This device's owner did not play in that match."})

        limit = settings.DEMO_MAX_UPLOAD_BYTES
        tmp = tempfile.NamedTemporaryFile(suffix=".dem", delete=False)
        try:
            h, size = hashlib.sha256(), 0
            src = f if not f.name.lower().endswith(".zst") else zstandard.ZstdDecompressor().stream_reader(f)
            while chunk := src.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    raise ValidationError({"detail": "Demo is larger than the upload limit."})
                h.update(chunk)
                tmp.write(chunk)
            tmp.flush()
            tmp.seek(0)
            if tmp.read(8) != CS2_MAGIC:
                raise ValidationError({"detail": "Not a CS2 demo."})
            tmp.seek(0)
            demo = _ingest(tmp, h.hexdigest(), size, f"{mid}.dem", users)
        finally:
            tmp.close()
            os.unlink(tmp.name)
        return Response({"demo_id": demo.id, "status": demo.status, "users": len(users)}, status=status.HTTP_201_CREATED)


def _take_import_slot(user_id: int) -> bool:
    """Hourly caps on server-side FACEIT downloads: per user and for the whole server (FACEIT_IMPORTS_PER_HOUR_USER / _TOTAL)."""
    for key, limit in ((f"faceit-imports:u{user_id}", settings.FACEIT_IMPORTS_PER_HOUR_USER), ("faceit-imports:all", settings.FACEIT_IMPORTS_PER_HOUR_TOTAL)):
        cache.add(key, 0, 3600)
        try:
            if cache.incr(key) > limit:
                return False
        except ValueError:  # key expired between add and incr
            cache.set(key, 1, 3600)
    return True


class FaceitImportView(APIView):
    """POST → download the match's demo from FACEIT in the background and analyze it."""

    def post(self, request, faceit_match_id):
        u = request.user
        if not u.faceit_id or not settings.FACEIT_API_KEY:
            raise ValidationError({"detail": "Link your FACEIT account first."})
        if not any(r["faceit_match_id"] == faceit_match_id for r in history(u.faceit_id)):
            raise NotFound()
        key = _state_key(u.id, faceit_match_id)
        if cache.get(key) == "importing":
            return Response({"state": "importing"}, status=status.HTTP_202_ACCEPTED)
        if DemoUpload.objects.filter(user=u, demo__original_name=f"{faceit_match_id}.dem").exists():
            return Response({"state": "done"})  # never download the same match twice
        if not _take_import_slot(u.id):
            return Response({"detail": "Too many imports right now. Try again later.", "code": "import_rate_limit"},
                            status=status.HTTP_429_TOO_MANY_REQUESTS)
        try:
            url = _demo_url(u, faceit_match_id)
        except ValidationError:
            raise
        except Exception:
            raise ValidationError({"detail": "FACEIT is unavailable right now."})
        cache.set(key, "importing", 3600)
        threading.Thread(target=_import, args=(u.id, faceit_match_id, url), daemon=True).start()
        return Response({"state": "importing"}, status=status.HTTP_202_ACCEPTED)


def pair_rows(u, rows: list[dict]) -> None:
    """Set r["match_id"] on each FACEIT history row: the DemoLens match parsed from that FACEIT match, or None."""
    mine = [{"id": ps.match_id, "map_name": ps.match.map_name, "teams": ps.match.teams,
             "demo__original_name": ps.match.demo.original_name, "players__kills": ps.kills}
            for ps in PlayerMatchStat.objects.filter(user=u, match__demo__uploads__user=u)
            .select_related("match", "match__demo")]
    by_name = {m["demo__original_name"]: m["id"] for m in mine}
    claimed = {by_name[n] for n in by_name if n.startswith("1-") and n.endswith(".dem")}

    def my_first(teams):
        """[my score, their score] for a parsed match, by finding the user's side via their SteamID."""
        ordered = sorted(teams, key=lambda t: u.steam_id not in t.get("players", []))
        return [t.get("score", -1) for t in ordered] if len(ordered) == 2 else None

    for r in rows:
        r["match_id"] = by_name.get(f"{r['faceit_match_id']}.dem")  # agent-fetched demos are named after the match
        if r["match_id"] is None:
            # Hand-uploaded demos carry no id: same map, same result from my side, and about the same kills.
            for m in mine:
                if (m["id"] not in claimed and m["map_name"] == r["map"] and my_first(m["teams"]) == r["score"]
                        and abs(m["players__kills"] - r["kills"]) <= 2):
                    r["match_id"] = m["id"]
                    claimed.add(m["id"])
                    break


EXACT_DIFF, PARTIAL_DIFF = 0, 3  # total |kills|+|deaths|+|assists| difference vs FACEIT


def crosscheck(u, rows: list[dict]) -> dict[int, int]:
    """Compare each paired match's K/D/A with FACEIT's own stats and record the result on the match
    (spec §8.2): identical -> verified, within a few events -> partially verified, otherwise unverified.
    Returns {match_id: total difference}."""
    out: dict[int, int] = {}
    stats = {ps.match_id: ps for ps in PlayerMatchStat.objects.filter(user=u, match_id__in=[r["match_id"] for r in rows if r.get("match_id")])}
    for r in rows:
        ps = stats.get(r.get("match_id"))
        if not ps:
            continue
        diff = abs(ps.kills - r["kills"]) + abs(ps.deaths - r["deaths"]) + abs(ps.assists - r["assists"])
        out[ps.match_id] = diff
        level = (Match.Verification.VERIFIED if diff <= EXACT_DIFF else
                 Match.Verification.PARTIAL if diff <= PARTIAL_DIFF else Match.Verification.UNVERIFIED)
        m = Match.objects.get(pk=ps.match_id)
        check = {"source": "faceit_data_api", "diff": diff, "demolens": [ps.kills, ps.deaths, ps.assists],
                 "faceit": [r["kills"], r["deaths"], r["assists"]], "faceit_match_id": r["faceit_match_id"]}
        if m.verification != level or m.provenance.get("faceit_check") != check:
            m.verification = level
            m.provenance = {**m.provenance, "faceit_check": check}
            m.save(update_fields=["verification", "provenance"])
            from . import integrity

            integrity.refresh(m)  # the source cross-check is one of the integrity rules
    return out


def crosscheck_demo(demo) -> None:
    """After a demo is analyzed: verify it against FACEIT for every linked user who has a FACEIT account."""
    if not settings.FACEIT_API_KEY:
        return
    for up in demo.uploads.select_related("user"):
        u = up.user
        if not u.faceit_id:
            continue
        try:
            cache.delete(f"faceit-history:{u.faceit_id}")  # a just-finished match is not in a stale cache
            rows = history(u.faceit_id)
            pair_rows(u, rows)
            crosscheck(u, rows)
        except Exception:
            log.exception("faceit cross-check failed for user %s", u.pk)


class FaceitMatchesView(APIView):
    """GET → my FACEIT matches, each flagged with the imported DemoLens match id (or null)."""

    def get(self, request):
        u = request.user
        if not u.faceit_id or not settings.FACEIT_API_KEY:
            return Response({"results": [], "linked": bool(u.faceit_id), "error": "unavailable" if u.faceit_id else None})
        try:
            rows = history(u.faceit_id)
        except Exception:
            return Response({"results": [], "linked": True, "error": "unavailable"})
        pair_rows(u, rows)
        crosscheck(u, rows)

        for r in rows:
            if r["match_id"] and r["finished_at"]:  # remember when it was really played
                Match.objects.filter(pk=r["match_id"], played_at__isnull=True).update(
                    played_at=datetime.fromtimestamp(r["finished_at"], tz=timezone.utc))
            st = cache.get(_state_key(u.id, r["faceit_match_id"]))
            r["import_state"] = None if r["match_id"] else ("importing" if st == "importing" else "failed" if st else None)
            r["import_error"] = "Import failed. Please retry." if r["import_state"] == "failed" else ""
        return Response({"results": rows, "linked": True})
