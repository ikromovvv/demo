"""Authenticated Reels. The feed never returns a storage URL or a media ticket."""
from datetime import timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Count, Exists, F, OuterRef, Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.friends import blocked_ids, friend_ids, lock_user_pair
from accounts.models import User
from .models import Clip, DemoUpload, Reel, ReelLike

PAGE_SIZE = 12
MAX_REEL_BYTES = 80 * 1024 * 1024


def _ready():
    upload = DemoUpload.objects.filter(user_id=OuterRef("requested_by_id"), demo_id=OuterRef("match__demo_id"))
    return (Clip.objects.filter(Exists(upload), status=Clip.Status.READY, file__endswith=".mp4",
                                requested_by__is_active=True)
            .select_related("requested_by", "match", "reel")
            .only("id", "kind", "round_number", "file", "duration_s", "match__map_name", "requested_by__username",
                  "reel__id", "reel__filename", "reel__published_at", "reel__audience"))


def _visible(user, *, friends_only=False):
    """Use the same policy for listing, direct links, likes and video bytes."""
    friends = friend_ids(user)
    public = Q(reel__audience="public", requested_by__profile_visibility="public",
               requested_by__highlight_visibility="public")
    shared = Q(requested_by_id__in=friends, reel__audience__in=Reel.Audience.values,
               requested_by__profile_visibility__in=["friends", "public"],
               requested_by__highlight_visibility__in=["friends", "public"])
    access = shared if friends_only else Q(requested_by=user) | public | shared
    return (_ready().filter(access, reel__owner_id=F("requested_by_id"), reel__filename=F("file"))
            .exclude(requested_by_id__in=blocked_ids(user)))


def _audiences(user):
    visibility = {user.profile_visibility, user.highlight_visibility}
    if not visibility <= {"public", "friends"}:
        return []
    return ["friends", "public"] if visibility == {"public"} else ["friends"]


def _file_fits(clip):
    try:
        return 0 < clip.file.size <= MAX_REEL_BYTES
    except (OSError, ValueError, NotImplementedError):
        return False


def _version(clip):
    return salted_hmac("reel-file-v1", f"{clip.requested_by_id}:{clip.pk}:{clip.file.name}", algorithm="sha256").hexdigest()


def _entry(clip, user):
    post = getattr(clip, "reel", None)
    mine = clip.requested_by_id == user.pk
    row = {
        "id": post.pk if post else None, "mine": mine,
        "author": clip.requested_by.username, "author_id": clip.requested_by_id,
        "map": clip.match.map_name, "kind": clip.kind, "round": clip.round_number,
        "duration": clip.duration_s, "likes": clip.like_count, "liked": clip.liked,
        "published_at": post.published_at if post else None,
    }
    if mine:
        allowed = _audiences(user)
        hidden = bool(post and (post.filename != clip.file.name or not allowed))
        audience = None
        if post and not hidden:
            audience = post.audience if post.audience in allowed else "friends"
        row.update(clip=clip.pk, version=_version(clip), audience=audience, hidden=hidden)
    return row


class ReelView(APIView):
    permission_classes = [IsAuthenticated]

    def finalize_response(self, *args, **kwargs):
        response = super().finalize_response(*args, **kwargs)
        response["Cache-Control"] = "private, no-store"
        response["Referrer-Policy"] = "no-referrer"
        return response


class ReelsView(ReelView):
    def get(self, request):
        user = request.user
        scope = request.query_params.get("scope", "latest")
        kind = request.query_params.get("kind")
        if scope not in ("latest", "friends", "week", "mine") or kind and kind not in Clip.Kind.values:
            raise ValidationError()
        try:
            page = int(request.query_params.get("page", "1"))
            if not 1 <= page <= 1000000:
                raise ValueError
        except ValueError:
            raise ValidationError() from None
        clips = (_ready().filter(requested_by=user) if scope == "mine"
                 else _visible(user, friends_only=scope == "friends"))
        if kind:
            clips = clips.filter(kind=kind)
        if "post" in request.query_params:
            try:
                post_id = UUID(request.query_params["post"])
            except ValueError:
                raise NotFound() from None
            clips = clips.filter(reel__id=post_id)
        clips = clips.annotate(like_count=Count("reel__likes"), liked=Exists(
            ReelLike.objects.filter(reel=OuterRef("reel__pk"), user=user)))
        if scope == "week":
            now = timezone.localtime(timezone.now(), ZoneInfo("Asia/Tashkent"))
            start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
            # A multi-match edit has no single date. Never substitute the publication or upload date.
            clips = clips.filter(sources=[], match__played_at__gte=start, match__played_at__lte=now)
            order = ("-like_count", "-match__played_at", "-pk")
        else:
            order = ("-created_at", "-pk") if scope == "mine" else ("-reel__published_at", "-pk")
        offset = (page - 1) * PAGE_SIZE
        rows = list(clips.order_by(*order)[offset:offset + PAGE_SIZE + 1])
        return Response({"results": [_entry(c, user) for c in rows[:PAGE_SIZE]], "more": len(rows) > PAGE_SIZE,
                         "audiences": _audiences(user)})


class PublishView(ReelView):
    @transaction.atomic
    def post(self, request, clip_id):
        if clip_id >= 2**63:
            raise NotFound()
        owner = get_object_or_404(User.objects.select_for_update(), pk=request.user.pk, is_active=True)
        clip = get_object_or_404(_ready().select_for_update(of=("self",)), pk=clip_id, requested_by=owner)
        data = request.data
        if clip.sources or not _file_fits(clip):
            raise ValidationError({"detail": "Publish a single-match clip up to 80 MiB."})
        if (not isinstance(data, dict) or data.get("consent") is not True or
                data.get("audience") not in _audiences(owner) or data.get("version") != _version(clip)):
            raise ValidationError({"detail": "Check privacy, preview the current clip and confirm its audience."})
        post, created = Reel.objects.get_or_create(clip=clip, defaults={
            "owner": owner, "filename": clip.file.name, "audience": data["audience"],
        })
        if post.owner_id != owner.pk or post.filename != clip.file.name or post.audience != data["audience"]:
            return Response({"detail": "Withdraw the existing publication first."}, status=409)
        return Response({"id": post.pk}, status=201 if created else 200)


class WithdrawView(ReelView):
    @transaction.atomic
    def delete(self, request, post_id):
        get_object_or_404(Reel.objects.select_for_update(), pk=post_id, owner=request.user).delete()
        return Response(status=204)


class ReelVideoView(ReelView):
    def get(self, request, post_id=None, clip_id=None):
        if post_id is not None:
            clip = get_object_or_404(_visible(request.user), reel__pk=post_id)
        else:
            if clip_id >= 2**63:
                raise NotFound()
            clip = get_object_or_404(_ready(), requested_by=request.user, pk=clip_id)
            if request.query_params.get("version") != _version(clip):
                raise NotFound()
        if not _file_fits(clip):
            return Response({"detail": "Reels previews support videos up to 80 MiB."}, status=413)
        try:
            stream = clip.file.open("rb")
        except FileNotFoundError:
            raise NotFound() from None
        return FileResponse(stream, filename="reel.mp4", content_type="video/mp4")


class LikeView(ReelView):
    @transaction.atomic
    def put(self, request, post_id):
        owner = get_object_or_404(Reel.objects.only("owner_id"), pk=post_id).owner_id
        lock_user_pair(request.user.pk, owner)
        get_object_or_404(Reel.objects.select_for_update(), pk=post_id)
        get_object_or_404(_visible(request.user).exclude(requested_by=request.user), reel__pk=post_id)
        ReelLike.objects.get_or_create(reel_id=post_id, user=request.user)
        return Response(status=204)

    def delete(self, request, post_id):
        ReelLike.objects.filter(reel_id=post_id, user=request.user).delete()
        return Response(status=204)
