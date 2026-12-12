from django.core.management.base import BaseCommand

from accounts.models import User
from matches.faceit_history import crosscheck, history, pair_rows


class Command(BaseCommand):
    help = "Cross-check every analyzed match against FACEIT's own K/D/A (sets Match.verification) and print the result."

    def handle(self, *args, **opts):
        for u in User.objects.exclude(faceit_id="").exclude(faceit_id__isnull=True):
            rows = history(u.faceit_id)
            pair_rows(u, rows)
            diffs = crosscheck(u, rows)
            self.stdout.write(f"{u.username}: {len(diffs)} matches checked, "
                              f"{sum(1 for d in diffs.values() if d == 0)} identical, "
                              f"{sum(1 for d in diffs.values() if d > 3)} off by more than 3")
            for mid, d in sorted(diffs.items()):
                if d:
                    self.stdout.write(f"  match {mid}: differs by {d}")
