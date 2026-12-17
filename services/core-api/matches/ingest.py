"""Admission and persistence shared by manual uploads and FACEIT imports."""
from dataclasses import dataclass
import logging

from django.core.files import File
from django.db import connection, transaction

from accounts.entitlements import storage_check, storage_usage
from accounts.models import User

from .models import Demo, DemoUpload
from .replay_quota import replay_admission
from .tasks import dispatch_demo

log = logging.getLogger(__name__)


class StorageQuota(Exception):
    pass


class FaceitLinkChanged(Exception):
    pass


@dataclass(frozen=True)
class IngestResult:
    demo: Demo
    created: bool
    admitted_user_ids: frozenset[int]


def _lock_digest(digest: str) -> None:
    if connection.vendor == "postgresql":
        # Lock even when the demo row doesn't exist yet. A collision only serializes two uploads.
        key = int.from_bytes(bytes.fromhex(digest[:16]), byteorder="big", signed=True)
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [key])


def ingest_demo(file, digest: str, size: int, name: str, user_ids, *,
                source=Demo.Source.MANUAL_UPLOAD, required_user_id: int | None = None,
                faceit_ids: dict[int, str] | None = None) -> IngestResult:
    targets = set(user_ids)
    stored_file = None
    try:
        with transaction.atomic():
            _lock_digest(digest)
            demo = Demo.objects.select_for_update().filter(sha256=digest).first()
            links = {
                owner_id: (denial, pending)
                for owner_id, denial, pending in DemoUpload.objects.filter(demo=demo).values_list(
                    "user_id", "replay_denial", "replay_pending",
                )
            } if demo else {}
            held = links.keys()
            retained = bool(demo and demo.file)
            restoring = held if not retained else set()
            owners = (User.objects.select_for_update().filter(pk__in=targets | restoring)
                      .only("id", "role", "is_active", "faceit_id").order_by("pk"))
            users = {user.pk: user for user in owners}
            eligible = {pk for pk in targets if pk in users and users[pk].is_active}
            if faceit_ids is not None:
                eligible = {pk for pk in eligible if faceit_ids.get(pk) and users[pk].faceit_id == faceit_ids[pk]}
                if not eligible or (required_user_id is not None and required_user_id not in eligible):
                    raise FaceitLinkChanged("The FACEIT link changed during import. Check your linked account and retry.")
            paying = ((eligible - held) if retained else (eligible | restoring)) & users.keys()
            used = storage_usage(paying) if paying else {}
            incoming = demo.size_bytes if retained else size
            errors = {pk: detail for pk in paying
                      if (detail := storage_check(users[pk], incoming, used=used.get(pk, 0)))}
            if restoring & errors.keys():
                message = errors.get(required_user_id, "This shared demo cannot be restored within storage limits.")
                raise StorageQuota(message)
            admitted = frozenset(eligible - errors.keys())
            if required_user_id is not None and required_user_id not in admitted:
                raise StorageQuota(errors.get(required_user_id, "This account cannot import the demo."))
            if not admitted:
                raise StorageQuota("No eligible account can store this demo within its storage limit.")

            created = demo is None
            if created:
                demo = Demo(sha256=digest, original_name=name[:255], size_bytes=size, source=source)
            if not retained:
                file.seek(0)
                demo.file.save(name, File(file), save=False)
                stored_file = demo.file
                demo.size_bytes = size
                demo.raw_retention_until = demo.retention_warned_at = None
                if created:
                    demo.save(force_insert=True)
                else:
                    demo.save(update_fields=["file", "size_bytes", "raw_retention_until", "retention_warned_at"])
            new_links = admitted - held
            retry = required_user_id in admitted and any(links.get(required_user_id, ()))
            replay_candidates = new_links | ({required_user_id} if retry else set())
            denials, pending = replay_admission(demo, [users[pk] for pk in replay_candidates], created=created)
            if new_links:
                DemoUpload.objects.bulk_create([
                    DemoUpload(demo=demo, user_id=pk, replay_denial=denials.get(pk, ""), replay_pending=pk in pending)
                    for pk in sorted(new_links)
                ])
            if retry:
                state = denials.get(required_user_id, ""), required_user_id in pending
                if state != links[required_user_id]:
                    DemoUpload.objects.filter(demo=demo, user_id=required_user_id).update(
                        replay_denial=state[0], replay_pending=state[1],
                    )
            if created or Demo.objects.filter(pk=demo.pk, status=Demo.Status.FAILED).update(status=Demo.Status.DOWNLOADED):
                transaction.on_commit(lambda: dispatch_demo(demo.pk), robust=True)
    except Exception:
        if stored_file is not None:
            try:
                stored_file.storage.delete(stored_file.name)
            except Exception:
                log.exception("Could not clean up a demo upload after database failure")
        raise
    demo.refresh_from_db()
    return IngestResult(demo, created, admitted)
