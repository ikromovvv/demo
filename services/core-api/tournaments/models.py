from django.conf import settings
from django.db import models


class Tournament(models.Model):
    """A bracket or group tournament run by its owner (spec §5.9 community, Phase 6 "tournaments and brackets")."""
    class Status(models.TextChoices):
        OPEN = "open"
        RUNNING = "running"
        FINISHED = "finished"
        CANCELLED = "cancelled"

    class Format(models.TextChoices):
        SINGLE = "single"
        DOUBLE = "double"
        GROUPS = "groups"  # round-robin groups, then a single-elimination playoff

    class Mode(models.TextChoices):
        SOLO = "solo"
        TEAM = "team"

    mode = models.CharField(max_length=4, choices=Mode.choices, default=Mode.SOLO, db_default=Mode.SOLO)
    champion_team_name = models.CharField(max_length=64, blank=True, default="", db_default="")
    format = models.CharField(max_length=8, choices=Format.choices, default=Format.SINGLE)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tournaments_owned")
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=500, blank=True)
    max_players = models.PositiveSmallIntegerField(default=16)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    champion = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="tournaments_won")
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class Entry(models.Model):
    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name="entries")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tournament_entries")
    # Keep the bracket name stable if the team is renamed or deleted.
    team_id = models.PositiveBigIntegerField(null=True, blank=True)
    team_name = models.CharField(max_length=64, blank=True, default="", db_default="")
    seed = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tournament", "user"], name="uniq_tournament_entry"),
            models.UniqueConstraint(fields=["tournament", "team_id"], name="uniq_tournament_team"),
        ]
        ordering = ["created_at", "id"]


class Fixture(models.Model):
    """One bracket slot. Round 1 is the first round; slot counts from the top of the bracket. A missing player in round 1 is a bye."""
    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name="fixtures")
    stage = models.CharField(max_length=8, default="main")  # main | winners | losers | final | group | playoff
    group = models.PositiveSmallIntegerField(default=0)  # 1.. for group-stage matches
    a_void = models.BooleanField(default=False)  # double elimination: nobody will ever arrive on this side (a bye upstream)
    b_void = models.BooleanField(default=False)
    round = models.PositiveSmallIntegerField()
    slot = models.PositiveSmallIntegerField()
    player_a = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    player_b = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    winner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    bye = models.BooleanField(default=False)
    score_a = models.PositiveSmallIntegerField(null=True, blank=True)
    score_b = models.PositiveSmallIntegerField(null=True, blank=True)
    counter_a = models.PositiveSmallIntegerField(null=True, blank=True)
    counter_b = models.PositiveSmallIntegerField(null=True, blank=True)
    reported_by = models.CharField(max_length=1, blank=True, default="", db_default="")


    class Meta:
        constraints = [models.UniqueConstraint(fields=["tournament", "stage", "group", "round", "slot"], name="uniq_fixture_place")]
        ordering = ["stage", "group", "round", "slot"]
