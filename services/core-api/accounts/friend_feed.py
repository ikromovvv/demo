"""Recent friend uploads with a known play time. Resolve all permissions on each page."""
import re

from django.db.models import Exists, OuterRef, Q
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from matches.models import DemoUpload, PlayerMatchStat

from .models import Friendship, User, UserBlock

PAGE_SIZE = 20


def visible_uploads(viewer):
    # A single database snapshot prevents loading a second page with stale friend IDs.
    pair = Q(requester=viewer, addressee=OuterRef("user_id")) | Q(addressee=viewer, requester=OuterRef("user_id"))
    blocks = Q(blocker=viewer, blocked=OuterRef("user_id")) | Q(blocked=viewer, blocker=OuterRef("user_id"))
    participation = PlayerMatchStat.objects.filter(
        match_id=OuterRef("demo__match__id"), steamid=OuterRef("user__steam_id")
    )
    shared = [User.Visibility.FRIENDS, User.Visibility.PUBLIC]
    return DemoUpload.objects.filter(
        Exists(Friendship.objects.filter(pair, accepted=True)),
        ~Exists(UserBlock.objects.filter(blocks)),
        Exists(participation),
        user__is_active=True, user__profile_visibility__in=shared, user__match_visibility__in=shared,
        user__steam_id__isnull=False, demo__match__played_at__isnull=False,
    ).exclude(user__steam_id="").order_by("-pk")


class FriendFeedView(APIView):
    def get(self, request):
        uploads = visible_uploads(request.user)
        before = request.query_params.get("before")
        if before is not None:
            if not re.fullmatch(r"[1-9][0-9]{0,18}", before) or int(before) >= 2**63:
                raise ValidationError({"before": "Invalid page cursor."})
            uploads = uploads.filter(pk__lt=int(before))
        page = list(uploads.values_list(
            "pk", "user__username", "user__faceit_nickname", "demo__match__map_name", "demo__match__played_at"
        )[:PAGE_SIZE + 1])
        results = [
            {"id": pk, "username": username, "name": nickname or username, "map_name": map_name, "played_at": played_at}
            for pk, username, nickname, map_name, played_at in page[:PAGE_SIZE]
        ]
        response = Response({"results": results, "next_before": results[-1]["id"] if len(page) > PAGE_SIZE else None})
        response["Cache-Control"] = "private, no-store"
        return response
