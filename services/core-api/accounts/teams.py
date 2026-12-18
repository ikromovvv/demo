"""Teams, invitations and the coach dashboard (spec §3.3, §5.9).

Each team membership has its own role. Only the owner invites, changes roles and removes people. Members can
enable or revoke access to their stats for the owner and coaches with `share_stats`. New memberships begin
with stats sharing disabled. Teams are invisible to non-members (404)."""
from __future__ import annotations

from collections import defaultdict

from django.db import IntegrityError, transaction
from django.db.models import Count, Exists, F, OuterRef, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .friends import blocked_ids, is_blocked, lock_user_pair
from .models import Team, TeamInvite, TeamMembership, User
from .notifications import notify

R = TeamMembership.Role
MAX_TEAMS_PER_USER = 5
MAX_MEMBERS = 30
INVITE_ROLES = (R.MEMBER, R.COACH)
PRIVATE_RESPONSE = {"Cache-Control": "private, no-store"}


def _membership(request, team_id) -> TeamMembership:
    return get_object_or_404(TeamMembership.objects.select_related("team", "user"), team_id=team_id, user=request.user)


def _owner(request, team_id) -> TeamMembership:
    m = _membership(request, team_id)
    if m.role != R.OWNER:
        raise PermissionDenied("Only the team owner can do this.")
    return m


def _team_row(m: TeamMembership, members: int) -> dict:
    return {"id": m.team_id, "name": m.team.name, "tag": m.team.tag, "role": m.role,
            "members": members}


def _check_team_limit(user):
    """Check the limit while holding the user row lock shared by create and accept."""
    if user.team_memberships.count() >= MAX_TEAMS_PER_USER:
        raise ValidationError({"detail": f"You can be in at most {MAX_TEAMS_PER_USER} teams."})


def _active_owner_membership(team_id, inviter_id):
    return TeamMembership.objects.filter(
        team_id=team_id, user_id=inviter_id, role=R.OWNER, user__is_active=True,
    )


class TeamsView(APIView):
    """GET → my teams. POST {name, tag} → create one (the creator becomes its owner)."""

    def get(self, request):
        ms = request.user.team_memberships.select_related("team").annotate(member_count=Count("team__memberships"))
        return Response({"results": [_team_row(m, m.member_count) for m in ms]}, headers=PRIVATE_RESPONSE)

    def post(self, request):
        name = str(request.data.get("name") or "").strip()[:64]
        tag = str(request.data.get("tag") or "").strip()[:8]
        if len(name) < 2:
            raise ValidationError({"name": "A team needs a name of at least 2 characters."})
        with transaction.atomic():
            lock_user_pair(request.user.pk, request.user.pk)
            _check_team_limit(request.user)
            team = Team.objects.create(name=name, tag=tag, created_by=request.user)
            m = TeamMembership.objects.create(team=team, user=request.user, role=R.OWNER)
        return Response(_team_row(m, 1), status=status.HTTP_201_CREATED, headers=PRIVATE_RESPONSE)


class TeamDetailView(APIView):
    """GET → roster, my role, pending invites (owner). DELETE → the owner disbands the team."""

    def get(self, request, team_id):
        me = _membership(request, team_id)
        roster = [{"user_id": m.user_id, "name": m.user.faceit_nickname or m.user.username, "username": m.user.username,
                   "role": m.role, "joined_at": m.joined_at, "share_stats": m.share_stats}
                  for m in me.team.memberships.select_related("user").order_by("joined_at")]
        out = {"id": me.team_id, "name": me.team.name, "tag": me.team.tag, "my_role": me.role, "my_user_id": request.user.id,
               "my_share_stats": me.share_stats, "roster": roster}
        if me.role == R.OWNER:
            out["invites"] = [{"id": i.id, "username": i.user.username, "role": i.role}
                              for i in me.team.invites.exclude(user_id__in=blocked_ids(me.user)).select_related("user")]
        return Response(out, headers=PRIVATE_RESPONSE)

    def delete(self, request, team_id):
        _owner(request, team_id).team.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TeamInviteView(APIView):
    """POST {username, role} (owner) → invite a user as member or coach. They get a notification and decide."""

    def post(self, request, team_id):
        _owner(request, team_id)
        role = request.data.get("role", R.MEMBER)
        if role not in INVITE_ROLES:
            raise ValidationError({"role": "Invite as member or coach."})
        target = User.objects.filter(username__iexact=str(request.data.get("username") or "").strip()).first()
        if not target:
            raise ValidationError({"username": "No such user."})
        with transaction.atomic():
            lock_user_pair(request.user.pk, target.pk)
            owner = _active_owner_membership(team_id, request.user.pk)
            me = get_object_or_404(owner.select_related("team").select_for_update(of=("self",)))
            if is_blocked(request.user, target):
                raise ValidationError({"username": "No such user."})
            if me.team.memberships.filter(user=target).exists():
                raise ValidationError({"username": "Already in this team."})
            if me.team.memberships.count() + me.team.invites.count() >= MAX_MEMBERS:
                raise ValidationError({"detail": f"A team holds at most {MAX_MEMBERS} people."})
            try:
                inv = TeamInvite.objects.create(team=me.team, user=target, role=role, invited_by=request.user)
            except IntegrityError:
                raise ValidationError({"username": "Already invited."})
            notify(target, "team_invite", url="/teams", dedupe_key=f"team_invite:{inv.id}",
                   defer_delivery=True, team=me.team.name, role=role)
        return Response({"id": inv.id}, status=status.HTTP_201_CREATED, headers=PRIVATE_RESPONSE)


class MyInvitesView(APIView):
    """GET → invitations waiting for me. POST {id, accept: bool} → answer one."""

    def get(self, request):
        owner = _active_owner_membership(OuterRef("team_id"), OuterRef("invited_by_id"))
        invs = (request.user.team_invites.filter(Exists(owner), role__in=INVITE_ROLES)
                .exclude(invited_by_id__in=blocked_ids(request.user)).select_related("team", "invited_by"))
        return Response({"results": [{"id": i.id, "team": i.team.name, "role": i.role,
                                      "from": i.invited_by.faceit_nickname or i.invited_by.username} for i in invs]},
                        headers=PRIVATE_RESPONSE)

    @transaction.atomic
    def post(self, request):
        pending = TeamInvite.objects.filter(pk=request.data.get("id"), user=request.user)
        candidate = get_object_or_404(pending.only("invited_by_id", "team_id"))
        accept = request.data.get("accept") is True
        lock_user_pair(candidate.invited_by_id, request.user.pk)
        inv = get_object_or_404(
            pending.filter(invited_by_id=candidate.invited_by_id, team_id=candidate.team_id)
            .select_related("invited_by").select_for_update(of=("self",)),
        )
        if is_blocked(inv.invited_by, request.user):
            raise Http404
        if accept:
            if inv.role not in INVITE_ROLES:
                raise Http404
            owner = _active_owner_membership(inv.team_id, inv.invited_by_id).only("pk").select_for_update(of=("self",))
            get_object_or_404(owner)
            _check_team_limit(request.user)
            TeamMembership.objects.get_or_create(team_id=inv.team_id, user=request.user, defaults={"role": inv.role})
        inv.delete()
        return Response({"accepted": accept}, headers=PRIVATE_RESPONSE)


class TeamMemberView(APIView):
    """PATCH {role} (owner) changes a member/coach role. PATCH {share_stats} is the member's own consent switch.
    DELETE removes a member (owner) or lets me leave (not the owner: disband or hand over first)."""

    def patch(self, request, team_id, user_id):
        me = _membership(request, team_id)
        if "share_stats" in request.data:
            if user_id != request.user.id:
                raise PermissionDenied("Only you can change whether your stats are shared.")
            me.share_stats = request.data["share_stats"] is True
            me.save(update_fields=["share_stats"])
            return Response({"share_stats": me.share_stats}, headers=PRIVATE_RESPONSE)
        if me.role != R.OWNER:
            raise PermissionDenied("Only the team owner can do this.")
        target = get_object_or_404(TeamMembership, team_id=team_id, user_id=user_id)
        role = request.data.get("role")
        if target.role == R.OWNER or role not in (R.MEMBER, R.COACH):
            raise ValidationError({"role": "Choose member or coach; the owner's role cannot change."})
        target.role = role
        target.save(update_fields=["role"])
        return Response({"role": role})

    def delete(self, request, team_id, user_id):
        me = _membership(request, team_id)
        target = get_object_or_404(TeamMembership, team_id=team_id, user_id=user_id)
        if target.role == R.OWNER:
            raise ValidationError({"detail": "The owner cannot leave; disband the team instead."})
        if user_id != request.user.id and me.role != R.OWNER:
            raise PermissionDenied("Only the team owner can remove others.")
        target.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TeamInviteCancelView(APIView):
    def delete(self, request, team_id, invite_id):
        _owner(request, team_id)
        get_object_or_404(TeamInvite, pk=invite_id, team_id=team_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _roster_rows(user_ids):
    """Match _mine per uploader without retrieving event streams or querying each player."""
    from matches.models import PlayerMatchStat

    uploads = "match__demo__uploads"
    rows = (PlayerMatchStat.objects
            .annotate(uploader=F(f"{uploads}__user_id"), linked_steam=F(f"{uploads}__user__steam_id"))
            .filter(Q(user_id=F("uploader")) | (Q(steamid=F("linked_steam")) & ~Q(linked_steam="")),
                    uploader__in=user_ids)
            .order_by("match__played_at", "match__created_at", "match_id")
            .values_list("uploader", "kills", "deaths", "rounds", "damage", "opening_kills", "opening_deaths",
                         "rating", "kast_pct", "headshot_kills", "clutch_attempts", "clutch_wins", "utility_damage",
                         named=True))
    grouped = defaultdict(list)
    for row in rows.iterator(chunk_size=512):
        grouped[row.uploader].append(row)
    return grouped


class TeamAnalyticsView(APIView):
    """GET → coach dashboard: every sharing member's career numbers and form (last 5 vs the 5 before), plus the team
    average. Owner and coaches only; plain members get 403 because the numbers belong to their teammates."""

    def get(self, request, team_id):
        from matches.analytics import _agg

        me = _membership(request, team_id)
        if me.role not in (R.OWNER, R.COACH):
            raise PermissionDenied("Only the owner and coaches see team analytics.")
        blocked = blocked_ids(request.user)
        rows_out, all_rows = [], []
        members = list(me.team.memberships.select_related("user").order_by("joined_at"))
        sharing = {m.user_id for m in members if m.share_stats and m.user.is_active and m.user_id not in blocked}
        grouped = _roster_rows(sharing)
        for m in members:
            shared = m.user_id in sharing
            entry = {"user_id": m.user_id, "name": m.user.faceit_nickname or m.user.username, "role": m.role, "shared": shared}
            if shared:
                rows = grouped[m.user_id]
                entry.update(career=_agg(rows) if rows else None, last5=_agg(rows[-5:]) if rows else None,
                             previous5=_agg(rows[-10:-5]) if len(rows) > 5 else None)
                if m.role != R.COACH:
                    all_rows += rows
            rows_out.append(entry)
        for e in rows_out:
            c, l, p = e.get("career"), e.get("last5"), e.get("previous5")
            # A drop of 0.2 rating between the two windows is worth a conversation; it is a prompt, not a verdict.
            e["attention"] = bool(l and p and l["rating"] is not None and p["rating"] is not None and p["rating"] - l["rating"] >= 0.2)
        return Response({"members": rows_out, "team": _agg(all_rows) if all_rows else None},
                        headers={"Cache-Control": "private, no-store"})
