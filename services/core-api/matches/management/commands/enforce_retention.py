import json

from django.core.management.base import BaseCommand

from matches.retention import run


class Command(BaseCommand):
    help = "Raw-demo retention. Dry run by default (reports what would happen); --apply makes the changes. Off unless DEMO_RETENTION_DAYS > 0."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **opts):
        result = run(apply=opts["apply"])
        self.stdout.write(("APPLIED " if opts["apply"] else "DRY RUN ") + json.dumps(result))
