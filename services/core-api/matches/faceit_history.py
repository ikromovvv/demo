"""The signed-in user's FACEIT CS2 match history (FACEIT Data API), so the list can show matches
whose demo has not been imported yet. One cached call per user: the stats endpoint carries map,
score and K/D/A, so no per-match requests are needed."""

import hashlib
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import logging
from math import isfinite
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
from django.db.models import Case, DateTimeField, When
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


def _num(v, cast=int, default=0):
    try:
        return cast(float(v))
    except (TypeError, ValueError, OverflowError):
        return default


def _canonical_match_id(match_id):
    if isinstance(match_id, str) and FACEIT_MATCH_ID.fullmatch(match_id):
        return match_id.lower()
    return match_id


def _source_integer(value):
    if type(value) is int and 0 <= value <= 999_999_999_999_999:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,15}", value):
        return int(value)
    return None


def history(faceit_id: str) -> list[dict]:
    key = f"faceit-history:{faceit_id}"
    hit = cache.get(key)
    if hit is not None and all(row.get("_schema") == 2 for row in hit):
        return [dict(row, faceit_match_id=_canonical_match_id(row["faceit_match_id"])) for row in hit]
    out = []
    for item in _stats(faceit_id):
        if not isinstance(item, dict) or not isinstance(fields := item.get("stats"), dict):
            continue
        match_id = fields.get("Match Id")
        map_name = fields.get("Map")
        if not isinstance(match_id, str) or not FACEIT_MATCH_ID.fullmatch(match_id):
            continue
        won = {"1": True, "0": False}.get(str(fields.get("Result")))
        score = [_source_integer(x.strip()) for x in str(fields.get("Score", "")).split("/")]
        # The source reports faction1/faction2. The outcome tells us which faction was ours.
        score = (sorted(score, reverse=bool(won)) if len(score) == 2 and None not in score
                 and (won is not None or score[0] == score[1]) else None)
        adr = _num(fields.get("ADR"), float, None)
        finished_ms = _source_integer(fields.get("Match Finished At"))
        row = {
            "faceit_match_id": _canonical_match_id(match_id), "map": map_name if isinstance(map_name, str) else "", "score": score,
            "won": won, "kills": _source_integer(fields.get("Kills")), "deaths": _source_integer(fields.get("Deaths")),
            "assists": _source_integer(fields.get("Assists")), "adr": adr if adr is not None and isfinite(adr) and adr >= 0 else None,
            "finished_at": finished_ms // 1000 if finished_ms is not None else None, "_schema": 2,
        }
        if _played_at(row) is None:
            row["finished_at"] = None
        out.append(row)
    cache.set(key, out, TTL)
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


def _require_cdn_url(url: str) -> None:
    if isinstance(url, str) and url.isascii() and not re.search(r"[\x00-\x20\x7f\\]", url):
        try:
            parsed = urllib.parse.urlsplit(url)
        except ValueError:
            pass
        else:
            if parsed.scheme == "https" and FACEIT_CDN_AUTHORITY.fullmatch(parsed.netloc):
                return
    raise ValidationError({"detail": "Unexpected demo host. Upload the demo file manually."})


def _demo_url(faceit_id: str, faceit_match_id: str) -> str:
    """The match's demo URL, only if the match is finished and the user played in it."""
    m = _api_json(MATCH_API + urllib.parse.quote(faceit_match_id))
    players = [p for f in (m.get("teams") or {}).values() for p in f.get("roster", [])]
    if not any(p.get("player_id") == faceit_id for p in players):
        raise ValidationError({"detail": "You did not play in this match."})
    urls = m.get("demo_url") or []
    if m.get("status") != "FINISHED" or not urls:
        raise ValidationError({"detail": "FACEIT has no demo for this match (yet, or it expired)."})
    return _signed(urls[0])


def _signed(resource_url: str) -> str:
    """FACEIT's demo_url is not downloadable as is: the Downloads API swaps it for a short-lived signed
    URL, but only for keys granted the downloads scope (FACEIT enables that on request)."""
    _require_cdn_url(resource_url)
    req = urllib.request.Request(
        "https://open.faceit.com/download/v2/demos/download", data=json.dumps({"resource_url": resource_url}).encode(),
        headers={"Authorization": f"Bearer {settings.FACEIT_API_KEY}", "Content-Type": "application/json"})
    try:
        with _open_faceit(req, timeout=15) as r:
            body = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise ValidationError({"detail": "Automatic download needs FACEIT's Downloads API access for this server's API key. "
                                             "Upload the demo file manually for now.", "code": "downloads_scope"}) from None
        raise ValidationError({"detail": f"FACEIT refused the download ({e.code}). Upload the demo file manually."}) from None
    url = (body.get("payload") or {}).get("download_url") or body.get("download_url")
    if not url:
        raise ValidationError({"detail": "FACEIT returned no download link."})
    _require_cdn_url(url)
    return url


def _download(url: str):
    """Stream the .dem.zst, decompress on the fly, hash it. Returns (temp file, sha256, size)."""
    _require_cdn_url(url)
    limit = settings.DEMO_MAX_UPLOAD_BYTES
    tmp = tempfile.NamedTemporaryFile(suffix=".dem", delete=False)
    h, size = hashlib.sha256(), 0
    try:
        with _open_faceit(urllib.request.Request(url), timeout=60) as r, \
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
    keys = [f"faceit-history:{faceit_ids[pk]}" for pk in result.admitted_user_ids]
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
        expected_faceit_id = u.faceit_id
        if not expected_faceit_id or not settings.FACEIT_API_KEY:
            raise ValidationError({"detail": "Link your FACEIT account first."})
        if not FACEIT_MATCH_ID.fullmatch(faceit_match_id):
            raise NotFound()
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
                threading.Thread(target=_import, args=(u.id, expected_faceit_id, faceit_match_id, url, reservation),
                                 daemon=True).start()
            except RuntimeError:
                log.warning("Could not start FACEIT import worker")
                return Response({"detail": "Could not start the import. Please try again."},
                                status=status.HTTP_503_SERVICE_UNAVAILABLE)
            launched = True
            return Response({"state": "importing"}, status=status.HTTP_202_ACCEPTED)
        finally:
            if not launched:
                _finish_import(u.id, key, reservation, previous)


def _has_evidence(row):
    score = row.get("score")
    return (
        isinstance(row.get("map"), str) and bool(row["map"])
        and isinstance(score, list) and len(score) == 2
        and all(type(value) is int and value >= 0 for value in (
            *score, row.get("kills"), row.get("deaths"), row.get("assists"),
        ))
    )


def _my_score(teams, steam_id):
    if not isinstance(teams, list) or len(teams) != 2:
        return None
    if any(not isinstance(team, dict) or not isinstance(team.get("players"), list) for team in teams):
        return None
    sides = [team for team in teams if steam_id in team["players"]]
    if len(sides) != 1:
        return None
    own = sides[0]
    other = next(team for team in teams if team is not own)
    scores = own.get("score"), other.get("score")
    return scores if all(type(value) is int and value >= 0 for value in scores) else None


def _owned_stats(u):
    return PlayerMatchStat.objects.filter(user=u, steamid=u.steam_id, match__demo__uploads__user=u)


def pair_rows(u, rows: list[dict]) -> None:
    """Associate valid FACEIT IDs and mutually unique manual-demo candidates."""
    for row in rows:
        row["faceit_match_id"] = _canonical_match_id(row["faceit_match_id"])
        row["match_id"] = None
    if not rows or not u.steam_id:
        return

    ids = Counter(row["faceit_match_id"] for row in rows if isinstance(row["faceit_match_id"], str))
    by_id = defaultdict(list)
    manual = defaultdict(list)
    mine = _owned_stats(u).order_by().values_list(
        "match_id", "match__demo__original_name", "match__map_name", "match__teams", "kills",
    )
    for match_id, name, map_name, teams, kills in mine:
        if name.lower().endswith(".dem") and FACEIT_MATCH_ID.fullmatch(name[:-4]):
            by_id[name[:-4].lower()].append(match_id)
        elif (score := _my_score(teams, u.steam_id)) is not None:
            manual[map_name, score].append((match_id, kills))

    candidates = {}
    demand = Counter()
    for i, row in enumerate(rows):
        faceit_id = row["faceit_match_id"]
        if not isinstance(faceit_id, str) or not FACEIT_MATCH_ID.fullmatch(faceit_id):
            continue
        if faceit_id in by_id:
            exact = by_id[faceit_id]
            if len(exact) == 1 and ids[faceit_id] == 1:
                row["match_id"] = exact[0]
            continue
        if _has_evidence(row):
            matches = [pk for pk, kills in manual.get((row["map"], tuple(row["score"])), ())
                       if abs(kills - row["kills"]) <= 2]
            candidates[i] = matches
            demand.update(matches)

    for i, matches in candidates.items():
        if len(matches) == 1 and demand[matches[0]] == 1 and ids[rows[i]["faceit_match_id"]] == 1:
            rows[i]["match_id"] = matches[0]


EXACT_DIFF, PARTIAL_DIFF = 0, 3  # total |kills|+|deaths|+|assists| difference vs FACEIT


def _played_at(row):
    timestamp = row.get("finished_at")
    if type(timestamp) is int and timestamp > 0:
        try:
            return datetime.fromtimestamp(timestamp, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            pass
    return None


def crosscheck(u, rows: list[dict], *, remember_played_at=False) -> dict[int, int]:
    """Compare paired K/D/A from real observations and record verification (spec §8.2)."""
    paired = [row for row in rows if row.get("match_id") and _has_evidence(row)
              and isinstance(row.get("faceit_match_id"), str) and FACEIT_MATCH_ID.fullmatch(row["faceit_match_id"])]
    if not paired or not u.steam_id:
        return {}
    ids = Counter(row["faceit_match_id"].lower() for row in paired)
    matches = Counter(row["match_id"] for row in paired)
    stats = {stat.match_id: stat for stat in _owned_stats(u).filter(match_id__in=matches)
             .select_related("match").only(
                 "match_id", "kills", "deaths", "assists", "match__verification",
                 "match__map_name", "match__provenance", "match__teams", "match__rounds_played",
                 "match__warnings", "match__risk_score", "match__risk_flags", "match__played_at",
             ).order_by()}
    out = {}
    timestamps = {}
    for row in paired:
        faceit_id = row["faceit_match_id"].lower()
        if ids[faceit_id] != 1 or matches[row["match_id"]] != 1:
            continue
        stat = stats.get(row["match_id"])
        if stat is None:
            continue
        match = stat.match
        if match.map_name != row["map"] or _my_score(match.teams, u.steam_id) != tuple(row["score"]):
            continue
        parsed = [stat.kills, stat.deaths, stat.assists]
        source = [row["kills"], row["deaths"], row["assists"]]
        diff = sum(abs(a - b) for a, b in zip(parsed, source, strict=True))
        out[match.pk] = diff
        level = (Match.Verification.VERIFIED if diff <= EXACT_DIFF else
                 Match.Verification.PARTIAL if diff <= PARTIAL_DIFF else Match.Verification.UNVERIFIED)
        check = {"source": "faceit_data_api", "diff": diff, "demolens": parsed,
                 "faceit": source, "faceit_match_id": faceit_id}
        if match.verification != level or (match.provenance or {}).get("faceit_check") != check:
            match.verification = level
            match.provenance = {**(match.provenance or {}), "faceit_check": check}
            match.save(update_fields=["verification", "provenance"])
            from . import integrity

            integrity.refresh(match)
        if remember_played_at and match.played_at is None and (timestamp := _played_at(row)) is not None:
            timestamps[match.pk] = timestamp

    if timestamps:
        Match.objects.filter(pk__in=timestamps, played_at__isnull=True).update(
            played_at=Case(*(When(pk=pk, then=value) for pk, value in timestamps.items()),
                           output_field=DateTimeField()),
        )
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
        crosscheck(u, rows, remember_played_at=True)

        keys = [_state_key(u.id, r["faceit_match_id"]) for r in rows if r["match_id"] is None]
        states = cache.get_many(keys) if keys else {}
        for r in rows:
            r.pop("_schema", None)
            st = _import_status(states.get(_state_key(u.id, r["faceit_match_id"])))
            r["import_state"] = None if r["match_id"] else ("importing" if st == "importing" else "failed" if st else None)
            messages = {"storage_quota": "This demo could not be stored within storage limits.",
                        "faceit_link_changed": "The FACEIT link changed during import. Check your linked account and retry."}
            r["import_error"] = messages.get(st, "Import failed. Please retry.") if r["import_state"] == "failed" else ""
        return Response({"results": rows, "linked": True})
