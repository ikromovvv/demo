"""Friends (spec §5.9) and the visibility rule that makes the "Friends" privacy level real.

can_view(level, owner, viewer): public → anyone, friends → the owner and their accepted friends, private → the owner only.
Unknown or anonymous viewers never pass a friends/private check."""
from __future__ import annotations

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Friendship, User
from .notifications import notify

MAX_FRIENDS = 200
MAX_PENDING_SENT = 50


def are_friends(a, b) -> bool:
    if not a or not b or not getattr(a, "is_authenticated", False) or not getattr(b, "is_authenticated", False) or a.pk == b.pk:
        return False
    return Friendship.objects.filter(accepted=True).filter(Q(requester=a, addressee=b) | Q(requester=b, addressee=a)).exists()


def can_view(level: str, owner, viewer) -> bool:
    if level == User.Visibility.PUBLIC:
        return True
    if not viewer or not getattr(viewer, "is_authenticated", False):
        return False
    if viewer.pk == owner.pk:
        return True
    return level == User.Visibility.FRIENDS and are_friends(owner, viewer)


def friend_ids(user) -> set[int]:
    rows = Friendship.objects.filter(accepted=True).filter(Q(requester=user) | Q(addressee=user)).values_list("requester_id", "addressee_id")
    return {b if a == user.pk else a for a, b in rows}


def _name(u) -> str:
    return u.faceit_nickname or u.username


class FriendsView(APIView):
    """GET → friends, requests waiting for me, requests I sent."""

    def get(self, request):
        me = request.user
        accepted = Friendship.objects.filter(accepted=True).filter(Q(requester=me) | Q(addressee=me)).select_related("requester", "addressee")
        friends = [{"user_id": (f.addressee if f.requester_id == me.pk else f.requester).pk,
                    "username": (f.addressee if f.requester_id == me.pk else f.requester).username,
                    "name": _name(f.addressee if f.requester_id == me.pk else f.requester), "since": f.created_at} for f in accepted]
        incoming = [{"id": f.id, "username": f.requester.username, "name": _name(f.requester)}
                    for f in Friendship.objects.filter(addressee=me, accepted=False).select_related("requester")]
        outgoing = [{"id": f.id, "user_id": f.addressee_id, "username": f.addressee.username, "name": _name(f.addressee)}
                    for f in Friendship.objects.filter(requester=me, accepted=False).select_related("addressee")]
        friends.sort(key=lambda f: f["name"].lower())
        return Response({"friends": friends, "incoming": incoming, "outgoing": outgoing})


class FriendRequestView(APIView):
    """POST {username} → send a request; if that user already asked me, accept theirs instead."""

    def post(self, request):
        me = request.user
        target = User.objects.filter(username__iexact=str(request.data.get("username") or "").strip()).first()
        if not target:
            raise ValidationError({"username": "No such user."})
        if target.pk == me.pk:
            raise ValidationError({"username": "You cannot add yourself."})
        if are_friends(me, target):
            raise ValidationError({"username": "Already friends."})
        with transaction.atomic():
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
        notify(target, "friend_request", url="/friends", dedupe_key=f"friend_request:{fr.id}", who=_name(me))
        return Response({"status": "sent", "id": fr.id}, status=status.HTTP_201_CREATED)


class FriendAnswerView(APIView):
    """POST friends/requests/<id> {accept: bool} → the addressee answers. Declining deletes the request silently."""

    def post(self, request, pk):
        fr = get_object_or_404(Friendship, pk=pk, addressee=request.user, accepted=False)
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
