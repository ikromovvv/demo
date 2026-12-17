import json

from django.core.management.base import BaseCommand, CommandError

from matches.models import Clip


class Command(BaseCommand):
    help = "Measure legacy MP4 sizes from storage metadata. Dry run by default."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Write measured sizes to the database.")
        parser.add_argument("--limit", type=int, default=100, help="Maximum clips to measure (1–1000).")
        parser.add_argument("--after-id", type=int, default=0, help="Resume after this clip ID.")
        parser.add_argument("--user-id", type=int, help="Measure clips requested by this account only.")

    def handle(self, *args, **options):
        limit = options["limit"]
        after_id = options["after_id"]
        user_id = options["user_id"]
        apply = options["apply"]
        if not 1 <= limit <= 1000:
            raise CommandError("--limit must be between 1 and 1000.")
        if not 0 <= after_id <= 2**63 - 1:
            raise CommandError("--after-id must be a nonnegative integer within the database ID range.")
        if user_id is not None and not 1 <= user_id <= 2**63 - 1:
            raise CommandError("--user-id must be a positive integer within the database ID range.")

        candidates = Clip.objects.filter(
            pk__gt=after_id, requested_by__isnull=False, status=Clip.Status.READY,
            file__isnull=False, size_bytes__isnull=True,
        ).exclude(file="")
        if user_id is not None:
            candidates = candidates.filter(requested_by_id=user_id)
        page = list(candidates.order_by("pk").values_list("pk", "requested_by_id", "file")[:limit + 1])
        has_more = len(page) > limit
        batch = page[:limit]
        storage = Clip._meta.get_field("file").storage
        measured = updated = failed = skipped = 0
        for clip_id, owner_id, name in batch:
            try:
                size = storage.size(name)
            except Exception:
                # Backends have different exception types. Keep provider details and file keys out of output.
                failed += 1
                continue
            if type(size) is not int or not 0 <= size <= 2**53 - 1:
                failed += 1
                continue
            measured += 1
            if apply:
                matched = candidates.filter(pk=clip_id, requested_by_id=owner_id, file=name).update(size_bytes=size)
                updated += matched
                skipped += 1 - matched

        self.stdout.write(json.dumps({
            "mode": "apply" if apply else "dry-run",
            "scanned": len(batch),
            "measured": measured,
            "updated": updated,
            "failed": failed,
            "skipped": skipped,
            "last_id": batch[-1][0] if batch else after_id,
            "has_more": has_more,
        }))
