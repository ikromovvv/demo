"""The signed-in user's FACEIT CS2 match history (FACEIT Data API), so the list can show matches
whose demo has not been imported yet. One cached call per user: the stats endpoint carries map,
score and K/D/A, so no per-match requests are needed."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import gzip
import hashlib
from io import BufferedReader
import json
import logging
import math
import re
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from uuid import uuid4

import zstandard
from django.conf import settings
from django.core.cache import cache
from django.db import connection, connections, transaction
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User

from .clips import AgentView
from .ingest import FaceitLinkChanged, StorageQuota, ingest_demo
from .models import Demo, DemoUpload, Match, PlayerMatchStat

log = logging.getLogger(__name__)
MATCH_API = "https://open.faceit.com/data/v4/matches/"
FACEIT_MATCH_ID = re.compile(r"1-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I | re.ASCII)
FACEIT_CDN_AUTHORITY = re.compile(
    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*faceit-cdn\.net(?::443)?", re.I | re.ASCII,
)
CS2_MAGIC = b"PBDEMS2\x00"

BASE = "https://open.faceit.com/data/v4/players/"
TTL = 300
IMPORT_TTL = 3600
AUTO_IMPORT_PAUSE_SECONDS = 3600
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
MAX_FINISHED_AT = 253_402_300_799  # 9999-12-31 23:59:59 UTC
_local_import_lock = threading.Lock()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def http_error_302(self, req, fp, code, msg, headers):
        # Leave the response to urllib's default HTTPError handler.
        return None

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


_faceit_http = urllib.request.build_opener(_NoRedirect)


def _open_faceit(request, *, timeout):
    try:
        return _faceit_http.open(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        error.close()
        raise


def _stats(faceit_id: str, limit: int = 100) -> list[dict]:
    q = urllib.parse.urlencode({"limit": limit})
    req = urllib.request.Request(f"{BASE}{urllib.parse.quote(faceit_id)}/games/cs2/stats?{q}",
                                 headers={"Authorization": f"Bearer {settings.FACEIT_API_KEY}"})
    with _open_faceit(req, timeout=15) as r:
        return json.load(r).get("items", [])


def _number(value) -> Decimal | None:
    if type(value) not in (str, int, float):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() and number >= 0 else None


def _count(value) -> int | None:
    number = _number(value)
    if number is None or number > 2**53 - 1 or number != number.to_integral_value():
        return None
    return int(number)


def _score(value, won: bool | None) -> list[int] | None:
    if won is None or not isinstance(value, str):
        return None
    parts = value.split("/")
    if len(parts) != 2:
        return None
    first, second = map(_count, parts)
    if first is None or second is None:
        return None
    # The API's score is faction1/faction2. Put the user's team first based on the result.
    return sorted((first, second), reverse=won)


def _canonical_match_id(match_id):
    if isinstance(match_id, str) and FACEIT_MATCH_ID.fullmatch(match_id):
        return match_id.lower()
    return match_id


def _history_key(faceit_id: str) -> str:
    return f"faceit-history:v2:{faceit_id}"


def history(faceit_id: str) -> list[dict]:
    key = _history_key(faceit_id)
    hit = cache.get(key)
    if hit is not None:
        return [dict(row, faceit_match_id=_canonical_match_id(row["faceit_match_id"])) for row in hit]
    out = []
    for it in _stats(faceit_id):
        s = it.get("stats") if isinstance(it, dict) else None
        if not isinstance(s, dict):
            continue
        mid = s.get("Match Id")
        if not isinstance(mid, str) or not FACEIT_MATCH_ID.fullmatch(mid):
            continue
        result = _count(s.get("Result"))
        won = result == 1 if result in (0, 1) else None
        map_name = s.get("Map")
        adr = _number(s.get("ADR"))
        adr = float(adr) if adr is not None else None
        finished_ms = _count(s.get("Match Finished At"))
        finished_at = finished_ms // 1000 if finished_ms is not None else None
        out.append({
            "faceit_match_id": _canonical_match_id(mid),
            "map": map_name.strip() if isinstance(map_name, str) else "",
            "score": _score(s.get("Score"), won),
            "won": won, "kills": _count(s.get("Kills")), "deaths": _count(s.get("Deaths")),
            "assists": _count(s.get("Assists")), "adr": adr if adr is not None and math.isfinite(adr) else None,
            "finished_at": finished_at if finished_at and finished_at <= MAX_FINISHED_AT else None,
        })
    cache.set(key, out, TTL)
    cache.set(key + ":synced", datetime.now(timezone.utc).isoformat(), 86400)
    return out


def _state_key(user_id: int, match_id: str) -> str:
    return f"faceit-import:{user_id}:{_canonical_match_id(match_id)}"


@contextmanager
def _import_state_lock(user_id: int):
    """Serialize short cache changes across PostgreSQL workers and local dev threads."""
    if connection.vendor == "postgresql":
        with transaction.atomic():
            # Reserve a separate advisory lock namespace from the demo digest lock.
            user_key = int.from_bytes(hashlib.sha256(str(user_id).encode()).digest()[:4], "big", signed=True)
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [0x46434954, user_key])
            yield
    else:
        with _local_import_lock:
            yield


def _import_status(state):
    # The bare string is used by previous versions.
    return "importing" if isinstance(state, tuple) else state


def _finish_import(user_id: int, key: str, reservation: tuple, result: str | None) -> None:
    with _import_state_lock(user_id):
        if cache.get(key) == reservation:
            if result is None:
                cache.delete(key)
            else:
                cache.set(key, result, IMPORT_TTL)


def _renew_import(user_id: int, key: str, reservation: tuple) -> bool:
    with _import_state_lock(user_id):
        return cache.get(key) == reservation and cache.touch(key, IMPORT_TTL)


def _api_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {settings.FACEIT_API_KEY}"})
    with _open_faceit(req, timeout=15) as r:
        return json.load(r)


def _auto_import_pause_key(token: str) -> str:
    digest = hashlib.sha256(token.encode()).hexdigest()
    return f"faceit-auto-import-paused:{digest}"


def _auto_import_enabled() -> bool:
    if (not settings.FACEIT_AUTO_IMPORT_ENABLED or not settings.FACEIT_API_KEY
            or not settings.FACEIT_DOWNLOADS_TOKEN):
        return False
    try:
        return not cache.get(_auto_import_pause_key(settings.FACEIT_DOWNLOADS_TOKEN))
    except Exception:
        return False


def _require_cdn_url(url: str, *, resource=False) -> None:
    if isinstance(url, str) and url.isascii() and not re.search(r"[\x00-\x20\x7f\\]", url):
        try:
            parsed = urllib.parse.urlsplit(url)
        except ValueError:
            pass
        else:
            allowed = FACEIT_CDN_AUTHORITY.fullmatch(parsed.netloc) or (resource and parsed.netloc == "demos.faceit.com")
            if parsed.scheme == "https" and allowed:
                return
    raise ValidationError({"detail": "FACEIT returned a demo host this server cannot use."})


def _eligible_resource(faceit_id: str, faceit_match_id: str) -> str:
    """The match's demo URL, only if the match is finished and the user played in it."""
    m = _api_json(MATCH_API + urllib.parse.quote(faceit_match_id))
    players = [p for f in (m.get("teams") or {}).values() for p in f.get("roster", [])]
    if not any(p.get("player_id") == faceit_id for p in players):
        raise ValidationError({"detail": "You did not play in this match."})
    urls = m.get("demo_url") or []
    if m.get("status") != "FINISHED" or not urls:
        raise ValidationError({"detail": "FACEIT has no demo for this match (yet, or it expired)."})
    _require_cdn_url(urls[0], resource=True)
    return urls[0]


def _demo_url(faceit_id: str, faceit_match_id: str) -> str:
    return _signed(_eligible_resource(faceit_id, faceit_match_id))


def newest_played(rows):
    """Select a single newest match. Never backfill an older game on refresh."""
    return max((r for r in rows if r.get("finished_at")), key=lambda r: r["finished_at"], default=None)


def _signed(resource_url: str) -> str:
    """FACEIT's demo_url is not downloadable as is: the Downloads API swaps it for a short-lived signed
    URL using a credential with the Downloads scope."""
    _require_cdn_url(resource_url, resource=True)
    token = settings.FACEIT_DOWNLOADS_TOKEN or (settings.FACEIT_API_KEY if settings.FACEIT_LEGACY_DOWNLOADS else "")
    if not token:
        raise ValidationError({"detail": "FACEIT downloads unavailable.", "code": "downloads_scope"})
    req = urllib.request.Request(
        "https://open.faceit.com/download/v2/demos/download", data=json.dumps({"resource_url": resource_url}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with _open_faceit(req, timeout=15) as r:
            body = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            if token and token == settings.FACEIT_DOWNLOADS_TOKEN:
                try:
                    cache.set(_auto_import_pause_key(token),
                              (datetime.now(timezone.utc) + timedelta(seconds=AUTO_IMPORT_PAUSE_SECONDS)).isoformat(),
                              AUTO_IMPORT_PAUSE_SECONDS)
                except Exception:
                    log.warning("Could not record FACEIT automatic import pause")
            raise ValidationError({"detail": "FACEIT Downloads authorization is required for automatic import.",
                                   "code": "downloads_scope"}) from None
        raise ValidationError({"detail": f"FACEIT did not issue a download link ({e.code})."}) from None
    url = (body.get("payload") or {}).get("download_url") or body.get("download_url")
    if not url:
        raise ValidationError({"detail": "FACEIT returned no download link."})
    _require_cdn_url(url)
    return url


def _download(url: str):
    """Download only from the approved CDN, with no redirect."""
    _require_cdn_url(url)
    with _open_faceit(urllib.request.Request(url), timeout=60) as source:
        return _unpack_demo(source)


def _unpack_demo(source):
    """Stream an archive to a bounded temp file and return (file, SHA-256, size)."""
    limit = settings.DEMO_MAX_UPLOAD_BYTES
    tmp = tempfile.NamedTemporaryFile(suffix=".dem", delete=False)
    h, size = hashlib.sha256(), 0
    try:
        with BufferedReader(source) as buffered:
            header = buffered.peek(4)
            if header.startswith(b"\x1f\x8b"):
                archive = gzip.GzipFile(fileobj=buffered)
            elif header.startswith(zstandard.FRAME_HEADER):
                archive = zstandard.ZstdDecompressor().stream_reader(buffered, closefd=False)
            else:
                raise ValueError("unsupported FACEIT demo archive")
            with archive:
                while chunk := archive.read(1 << 20):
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


def _import(user_id: int, expected_faceit_id: str, faceit_match_id: str, url: str, reservation: tuple):
    key = _state_key(user_id, faceit_match_id)
    try:
        if not _renew_import(user_id, key, reservation):
            return
        if not User.objects.filter(pk=user_id, is_active=True, faceit_id=expected_faceit_id).exists():
            raise FaceitLinkChanged
        tmp, digest, size = _download(url)
        try:
            if not _renew_import(user_id, key, reservation):
                return
            _ingest(tmp, digest, size, f"{faceit_match_id}.dem", {user_id: expected_faceit_id},
                    required_user_id=user_id)
        finally:
            import os
            tmp.close()
            os.unlink(tmp.name)
        _finish_import(user_id, key, reservation, None)
    except FaceitLinkChanged:
        _finish_import(user_id, key, reservation, "faceit_link_changed")
    except StorageQuota:
        _finish_import(user_id, key, reservation, "storage_quota")
    except Exception as exc:
        log.warning("FACEIT import failed (%s)", type(exc).__name__)
        _finish_import(user_id, key, reservation, "failed")
    finally:
        connections.close_all()


def _ingest(tmp, digest: str, size: int, name: str, faceit_ids: dict[int, str], *, required_user_id=None):
    """Store a FACEIT demo and invalidate history for admitted accounts after commit."""
    result = ingest_demo(tmp, digest, size, name, faceit_ids,
                         source=Demo.Source.FACEIT, required_user_id=required_user_id, faceit_ids=faceit_ids)
    keys = [_history_key(faceit_ids[pk]) for pk in result.admitted_user_ids]
    transaction.on_commit(lambda: cache.delete_many(keys), robust=True)
    return result


class AgentDemoView(AgentView):
    """The user's PC agent hands over a FACEIT demo (.dem or .dem.zst) it found in the Downloads folder.
    It is linked to eligible DemoLens users who played in that match."""

    parser_classes = [MultiPartParser]

    def post(self, request):
        import os
        f = request.FILES.get("file")
        mid = str(request.data.get("faceit_match_id", ""))
        if f is None or not FACEIT_MATCH_ID.fullmatch(mid):
            raise ValidationError({"detail": "file and a valid faceit_match_id are required."})
        mid = mid.lower()
        try:
            m = _api_json(MATCH_API + urllib.parse.quote(mid))
        except Exception:
            raise ValidationError({"code": "faceit_unavailable", "detail": "FACEIT is unavailable right now."})
        ids = [p.get("player_id") for t in (m.get("teams") or {}).values() for p in t.get("roster", [])]
        faceit_ids = dict(User.objects.filter(faceit_id__in=ids).values_list("pk", "faceit_id"))
        if not faceit_ids:
            raise ValidationError({"detail": "Nobody on this match has a DemoLens account."})
        owner = request.device.user if request.device else None
        if owner and (not owner.faceit_id or faceit_ids.get(owner.pk) != owner.faceit_id):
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
            result = _ingest(tmp, h.hexdigest(), size, f"{mid}.dem", faceit_ids,
                             required_user_id=owner.pk if owner else None)
        except zstandard.ZstdError as exc:
            raise ValidationError({"code": "invalid_demo", "detail": "Invalid compressed CS2 demo."}) from exc
        except FaceitLinkChanged as exc:
            return Response({"code": "faceit_link_changed", "detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except StorageQuota as exc:
            return Response({"code": "storage_quota", "detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        finally:
            tmp.close()
            os.unlink(tmp.name)
        return Response({"demo_id": result.demo.pk, "status": result.demo.status,
                         "users": len(result.admitted_user_ids)}, status=status.HTTP_201_CREATED)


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
        automatic = isinstance(request.data, dict) and request.data.get("automatic") is True
        return request_faceit_import(u, faceit_match_id, automatic=automatic)


def request_faceit_import(u, faceit_match_id, *, automatic=False, run_inline=False):
    """Use identical ownership, quota and download checks for the browser and worker."""
    expected_faceit_id = u.faceit_id
    if not expected_faceit_id or not settings.FACEIT_API_KEY:
        raise ValidationError({"detail": "Link your FACEIT account first."})
    if not FACEIT_MATCH_ID.fullmatch(faceit_match_id):
        raise NotFound()
    if automatic and not _auto_import_enabled():
        return Response({"detail": "Automatic FACEIT import is unavailable.", "code": "auto_import_unavailable"},
                        status=status.HTTP_403_FORBIDDEN)
    faceit_match_id = faceit_match_id.lower()
    key = _state_key(u.id, faceit_match_id)
    reservation = ("importing", uuid4().hex)
    with _import_state_lock(u.id):
        previous = cache.get(key)
        if _import_status(previous) == "importing":
            return Response({"state": "importing"}, status=status.HTTP_202_ACCEPTED)
        cache.set(key, reservation, IMPORT_TTL)
    launched = False
    try:
        try:
            rows = history(expected_faceit_id)
        except Exception:
            raise ValidationError({"detail": "FACEIT is unavailable right now."}) from None
        if not any(r["faceit_match_id"] == faceit_match_id for r in rows):
            raise NotFound()
        if automatic:
            latest = newest_played(rows)
            if not latest or latest["faceit_match_id"] != faceit_match_id:
                return Response({"code": "newer_match"}, status=status.HTTP_409_CONFLICT)
            pair_rows(u, rows)
            if latest.get("match_id"):
                previous = None
                return Response({"state": "done"})
        uploads = DemoUpload.objects.filter(user=u, demo__original_name=f"{faceit_match_id}.dem")
        if uploads.exists():
            previous = None
            return Response({"state": "done"})
        if not _take_import_slot(u.id):
            return Response({"detail": "Too many imports right now. Try again later.", "code": "import_rate_limit"},
                            status=status.HTTP_429_TOO_MANY_REQUESTS)
        try:
            url = _demo_url(expected_faceit_id, faceit_match_id)
        except ValidationError:
            raise
        except Exception:
            raise ValidationError({"detail": "FACEIT is unavailable right now."}) from None
        if not _renew_import(u.id, key, reservation):
            raise ValidationError({"detail": "Import status expired. Please try again."})
        try:
            args = (u.id, expected_faceit_id, faceit_match_id, url, reservation)
            if run_inline:
                _import(*args)
            else:
                threading.Thread(target=_import, args=args, daemon=True).start()
        except RuntimeError:
            log.warning("Could not start FACEIT import worker")
            return Response({"detail": "Could not start the import. Please try again."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        launched = True
        return Response({"state": "importing"}, status=status.HTTP_202_ACCEPTED)
    finally:
        if not launched:
            _finish_import(u.id, key, reservation, previous)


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
        if len(teams) != 2 or not u.steam_id:
            return None
        first, second = teams
        in_first = u.steam_id in first.get("players", [])
        in_second = u.steam_id in second.get("players", [])
        if in_first == in_second:
            return None
        return [first.get("score"), second.get("score")] if in_first else [second.get("score"), first.get("score")]

    for r in rows:
        r["faceit_match_id"] = _canonical_match_id(r["faceit_match_id"])
        r["match_id"] = by_name.get(f"{r['faceit_match_id']}.dem")  # agent-fetched demos are named after the match
        if r["match_id"] is None and r.get("map") and r.get("score") is not None and r.get("kills") is not None:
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
        faceit = [r.get("kills"), r.get("deaths"), r.get("assists")]
        if not ps or None in faceit:
            continue
        demolens = [ps.kills, ps.deaths, ps.assists]
        diff = sum(abs(parsed - provider) for parsed, provider in zip(demolens, faceit))
        out[ps.match_id] = diff
        level = (Match.Verification.VERIFIED if diff <= EXACT_DIFF else
                 Match.Verification.PARTIAL if diff <= PARTIAL_DIFF else Match.Verification.UNVERIFIED)
        m = Match.objects.get(pk=ps.match_id)
        check = {"source": "faceit_data_api", "diff": diff, "demolens": demolens,
                 "faceit": faceit, "faceit_match_id": r["faceit_match_id"]}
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
            cache.delete(_history_key(u.faceit_id))  # a just-finished match is not in a stale cache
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
            return Response({"results": [], "linked": bool(u.faceit_id), "error": "unavailable" if u.faceit_id else None,
                             "auto_import_enabled": False})
        try:
            rows = history(u.faceit_id)
        except Exception:
            return Response({"results": [], "linked": True, "error": "unavailable", "auto_import_enabled": False})
        pair_rows(u, rows)
        crosscheck(u, rows)

        include_sparse = request.query_params.get("sparse") == "1"
        results = []
        for r in rows:
            if r["match_id"] and r["finished_at"] is not None:  # remember when it was really played
                Match.objects.filter(pk=r["match_id"], played_at__isnull=True).update(
                    played_at=EPOCH + timedelta(seconds=r["finished_at"]))
            # Older clients assume a known score, outcome, K/D/A and date.
            if not include_sparse and (not r["map"] or any(
                r[field] is None for field in ("score", "won", "kills", "deaths", "assists", "finished_at")
            )):
                continue
            st = _import_status(cache.get(_state_key(u.id, r["faceit_match_id"])))
            r["import_state"] = None if r["match_id"] else ("importing" if st == "importing" else "failed" if st else None)
            messages = {"storage_quota": "This demo could not be stored within storage limits.",
                        "faceit_link_changed": "The FACEIT link changed during import. Check your linked account and retry."}
            r["import_error"] = messages.get(st, "Import failed. Please retry.") if r["import_state"] == "failed" else ""
            results.append(r)
        return Response({"results": results, "linked": True, "auto_import_enabled": _auto_import_enabled(),
                         "downloads_available": bool(settings.FACEIT_DOWNLOADS_TOKEN or settings.FACEIT_LEGACY_DOWNLOADS)})


class FaceitStatusView(APIView):
    """Read-only provider health. Never issue a signed demo request on Settings."""
    def get(self, request):
        fid = request.user.faceit_id
        data = {"linked": bool(fid), "matches": None, "last_sync": None,
                "automatic": False, "background": False, "retry_at": None, "level": None, "elo": None}
        if fid and settings.FACEIT_API_KEY:
            key = _history_key(fid)
            try:
                data["matches"] = len(history(fid))
            except Exception:
                log.info("FACEIT history unavailable for settings")
            data["last_sync"] = cache.get(key + ":synced")
            data["automatic"] = _auto_import_enabled()
            data["background"] = (data["automatic"]
                                  and (settings.FACEIT_NATIVE_BACKGROUND_SCHEDULER or not settings.CELERY_TASK_ALWAYS_EAGER)
                                  and request.user.pk in settings.FACEIT_BACKGROUND_USER_IDS)
            if settings.FACEIT_DOWNLOADS_TOKEN:
                pause = cache.get(_auto_import_pause_key(settings.FACEIT_DOWNLOADS_TOKEN))
                if isinstance(pause, str):
                    data["retry_at"] = pause
            rank = cache.get(key + ":rank")
            if rank is None:
                rank = {}
                try:
                    req = urllib.request.Request(BASE + urllib.parse.quote(fid, safe=""),
                                                 headers={"Authorization": f"Bearer {settings.FACEIT_API_KEY}"})
                    with _open_faceit(req, timeout=5) as response:
                        player = json.load(response)
                    game = player["games"]["cs2"]
                    if player["player_id"] == fid:
                        for field, source in (("level", "skill_level"), ("elo", "faceit_elo")):
                            value = game.get(source)
                            if type(value) is int and value >= 0:
                                rank[field] = value
                except (OSError, KeyError, ValueError, TypeError, AttributeError):
                    log.info("FACEIT ranking unavailable for settings")
                cache.set(key + ":rank", rank, TTL if rank else 30)
            data.update(rank)
        response = Response(data)
        response["Cache-Control"] = "private, no-store"
        return response
