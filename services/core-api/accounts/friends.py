"""Friends, blocks and profile visibility (spec §5.9).

Authenticated users in either direction of a block cannot view each other's profile, including public sections."""
from __future__ import annotations

from collections.abc import Mapping

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Friendship, Notification, TeamInvite, User, UserBlock
from .notifications import notify

MAX_FRIENDS = 200
MAX_PENDING_SENT = 50


def blocked_ids(user) -> set[int]:
    """IDs of users this account blocked or who blocked this account."""
    if not getattr(user, "is_authenticated", False):
        return set()
    rows = UserBlock.objects.filter(Q(blocker=user) | Q(blocked=user)).values_list("blocker_id", "blocked_id")
    return {b if a == user.pk else a for a, b in rows}


def is_blocked(a, b) -> bool:
    if not getattr(a, "is_authenticated", False) or not getattr(b, "is_authenticated", False) or a.pk == b.pk:
        return False
    return UserBlock.objects.filter(Q(blocker=a, blocked=b) | Q(blocker=b, blocked=a)).exists()


def lock_user_pair(first_id, second_id):
    """Serialize direct social writes against blocks using the same lock order."""
    ids = {first_id, second_id}
    locked = list(User.objects.select_for_update().filter(pk__in=ids).order_by("pk").values_list("pk", flat=True))
    if len(locked) != len(ids):
        raise Http404


def are_friends(a, b) -> bool:
    if not a or not b or not getattr(a, "is_authenticated", False) or not getattr(b, "is_authenticated", False) or a.pk == b.pk:
        return False
    return Friendship.objects.filter(accepted=True).filter(Q(requester=a, addressee=b) | Q(requester=b, addressee=a)).exists()


def can_view(level: str, owner, viewer) -> bool:
    if is_blocked(owner, viewer):
        return False
    if level == User.Visibility.PUBLIC:
        return True
    if not viewer or not getattr(viewer, "is_authenticated", False):
        return False
    if viewer.pk == owner.pk:
        return True
    return level == User.Visibility.FRIENDS and are_friends(owner, viewer)


def friend_ids(user) -> set[int]:
    rows = Friendship.objects.filter(accepted=True).filter(Q(requester=user) | Q(addressee=user)).values_list("requester_id", "addressee_id")
    return {b if a == user.pk else a for a, b in rows} - blocked_ids(user)


def profile_by_username(username: str) -> User | None:
    """Do not resolve a differently cased lookup to an arbitrary account."""
    exact = User.objects.filter(username=username).first()
    if exact is None:
        matches = list(User.objects.filter(username__iexact=username)[:2])
        if len(matches) != 1:
            return None
        exact = matches[0]
    return exact if exact.is_active else None


def _name(u, *, accepted=False) -> str:
    if u.profile_visibility == User.Visibility.PUBLIC or (accepted and u.profile_visibility == User.Visibility.FRIENDS):
        return u.faceit_nickname or u.username
    return u.username


class FriendsView(APIView):
    """GET → friends, requests waiting for me, requests I sent."""

    def get(self, request):
        me = request.user
        blocked = blocked_ids(me)
        visible = Friendship.objects.filter(requester__is_active=True, addressee__is_active=True).exclude(
            Q(requester_id__in=blocked) | Q(addressee_id__in=blocked))
        accepted = visible.filter(accepted=True).filter(Q(requester=me) | Q(addressee=me)).select_related("requester", "addressee")
        friends = [{"user_id": (f.addressee if f.requester_id == me.pk else f.requester).pk,
                    "username": (f.addressee if f.requester_id == me.pk else f.requester).username,
                    "name": _name(f.addressee if f.requester_id == me.pk else f.requester, accepted=True),
                    "since": f.created_at} for f in accepted]
        incoming = [{"id": f.id, "user_id": f.requester_id, "username": f.requester.username, "name": _name(f.requester)}
                    for f in visible.filter(addressee=me, accepted=False).select_related("requester")]
        outgoing = [{"id": f.id, "user_id": f.addressee_id, "username": f.addressee.username, "name": _name(f.addressee)}
                    for f in visible.filter(requester=me, accepted=False).select_related("addressee")]
        friends.sort(key=lambda f: f["name"].lower())
        return Response({"friends": friends, "incoming": incoming, "outgoing": outgoing},
                        headers={"Cache-Control": "private, no-store"})


class FriendRequestView(APIView):
    """POST {username} → send a request; if that user already asked me, accept theirs instead."""

    def post(self, request):
        me = request.user
        target = profile_by_username(str(request.data.get("username") or "").strip())
        if not target:
            raise ValidationError({"username": "No such user."})
        if target.pk == me.pk:
            raise ValidationError({"username": "You cannot add yourself."})
        with transaction.atomic():
            lock_user_pair(me.pk, target.pk)
            if is_blocked(me, target):
                raise ValidationError({"username": "No such user."})
            if are_friends(me, target):
                raise ValidationError({"username": "Already friends."})
            reverse = Friendship.objects.select_for_update().filter(requester=target, addressee=me, accepted=False).first()
            if reverse:
                reverse.accepted = True
                reverse.save(update_fields=["accepted"])
                return Response({"status": "friends"})
            if len(friend_ids(me)) >= MAX_FRIENDS:
                raise ValidationError({"detail": f"You can have at most {MAX_FRIENDS} friends."})
            if Friendship.objects.filter(requester=me, accepted=False).count() >= MAX_PENDING_SENT:
                raise ValidationError({"detail": "Too many requests waiting; wait for answers first."})
            try:
                fr = Friendship.objects.create(requester=me, addressee=target)
            except IntegrityError:
                raise ValidationError({"username": "Request already sent."})
            notify(target, "friend_request", url="/friends", dedupe_key=f"friend_request:{fr.id}",
                   defer_delivery=True, who=me.username)
        return Response({"status": "sent", "id": fr.id}, status=status.HTTP_201_CREATED)


class FriendAnswerView(APIView):
    """POST friends/requests/<id> {accept: bool} → the addressee answers. Declining deletes the request silently."""

    @transaction.atomic
    def post(self, request, pk):
        pending = Friendship.objects.filter(pk=pk, addressee=request.user, accepted=False)
        fr = get_object_or_404(pending.only("requester_id"))
        lock_user_pair(fr.requester_id, request.user.pk)
        fr = get_object_or_404(pending.select_related("requester").select_for_update(of=("self",)))
        if is_blocked(fr.requester, request.user):
            raise Http404
        if request.data.get("accept") is True:
            fr.accepted = True
            fr.save(update_fields=["accepted"])
            return Response({"accepted": True})
        fr.delete()
        return Response({"accepted": False})


class FriendDetailView(APIView):
    """DELETE friends/<user_id> → unfriend, or cancel my pending request to that user."""

    def delete(self, request, user_id):
        me = request.user
        qs = Friendship.objects.filter(Q(requester=me, addressee_id=user_id) | Q(requester_id=user_id, addressee=me, accepted=True))
        if not qs.exists():
            return Response(status=status.HTTP_404_NOT_FOUND)
        qs.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _block_row(user):
    return {"id": user.pk, "username": user.username, "name": user.username}


def _block_target(data):
    if not isinstance(data, Mapping) or set(data) not in ({"username"}, {"user_id"}):
        raise ValidationError({"detail": "Provide a username or a user ID."})
    if "user_id" in data:
        uid = data["user_id"]
        if type(uid) is not int or uid <= 0 or uid >= 2**63:
            raise ValidationError({"user_id": "Use a valid user ID."})
        target = User.objects.filter(pk=uid).first()
        if target is None:
            raise ValidationError({"user_id": "No such user."})
        return target

    username = data["username"]
    if not isinstance(username, str) or not username.strip():
        raise ValidationError({"username": "Enter a username."})
    username = username.strip()
    exact = User.objects.filter(username=username).first()
    if exact:
        return exact
    matches = list(User.objects.filter(username__iexact=username)[:2])
    if len(matches) != 1:
        raise ValidationError({"username": "No unique match. Use the exact username."})
    return matches[0]


def _pair_friendships(me, target):
    return Friendship.objects.filter(Q(requester=me, addressee=target) | Q(requester=target, addressee=me))


def _remove_contact(me, target):
    friendships = _pair_friendships(me, target)
    invites = TeamInvite.objects.filter(Q(invited_by=me, user=target) | Q(invited_by=target, user=me))
    keys = [f"friend_request:{pk}" for pk in friendships.filter(accepted=False).values_list("pk", flat=True)]
    keys += [f"team_invite:{pk}" for pk in invites.values_list("pk", flat=True)]
    Notification.objects.filter(user__in=(me, target), dedupe_key__in=keys).delete()
    friendships.delete()
    invites.delete()


class FriendBlocksView(APIView):
    def get(self, request):
        blocks = UserBlock.objects.filter(blocker=request.user).select_related("blocked").order_by("-created_at", "-id")
        return Response({"results": [_block_row(block.blocked) for block in blocks]})

    @transaction.atomic
    def post(self, request):
        me = request.user
        target = _block_target(request.data)
        if me.pk == target.pk:
            raise ValidationError({"username": "You cannot block yourself."})
        lock_user_pair(me.pk, target.pk)
        if "user_id" in request.data and not (
            _pair_friendships(me, target).exists() or UserBlock.objects.filter(blocker=me, blocked=target).exists()
        ):
            raise ValidationError({"user_id": "No such user."})
        _, created = UserBlock.objects.get_or_create(blocker=me, blocked=target)
        _remove_contact(me, target)
        return Response(_block_row(target), status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class FriendBlockView(APIView):
    @transaction.atomic
    def delete(self, request, user_id):
        lock_user_pair(request.user.pk, user_id)
        deleted, _ = UserBlock.objects.filter(blocker=request.user, blocked_id=user_id).delete()
        if not deleted:
            raise Http404
        return Response(status=status.HTTP_204_NO_CONTENT)
