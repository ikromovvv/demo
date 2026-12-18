from django.conf import settings
from django.db import models


def demo_path(instance, filename):
    from uuid import uuid4

    return f"demos/{uuid4().hex}.dem"


class Demo(models.Model):
    """One physical demo file, deduplicated by sha256. Users link to it via DemoUpload,
    so the same demo is parsed once even if all 10 players upload it."""

    class Status(models.TextChoices):  # user-visible states, spec §5.2
        WAITING = "waiting", "Waiting"
        UNAVAILABLE = "unavailable", "Unavailable"
        DOWNLOADED = "downloaded", "Downloaded"
        PARSING = "parsing", "Parsing"
        ANALYZED = "analyzed", "Analyzed"
        RENDERING = "rendering", "Rendering"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"
        NEEDS_ATTENTION = "needs_attention", "Needs attention"

    class Source(models.TextChoices):
        MANUAL_UPLOAD = "manual_upload", "Manual upload"
        DESKTOP_AGENT = "desktop_agent", "Desktop agent"
        FACEIT = "faceit", "FACEIT"
        STEAM = "steam", "Steam"

    sha256 = models.CharField(max_length=64, unique=True)
    file = models.FileField(upload_to=demo_path, null=True, blank=True)  # null once retention expires
    original_name = models.CharField(max_length=255)
    size_bytes = models.BigIntegerField()
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL_UPLOAD)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DOWNLOADED, db_index=True)
    error = models.TextField(blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    parse_attempts = models.PositiveSmallIntegerField(default=0)
    parse_lease_until = models.DateTimeField(null=True, blank=True)
    parse_retry_at = models.DateTimeField(null=True, blank=True)
    parse_notification_pending = models.BooleanField(default=False, db_index=True)
    parser_version = models.CharField(max_length=32, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    raw_retention_until = models.DateTimeField(null=True, blank=True)  # when the raw file may be removed (matches/retention.py)
    retention_warned_at = models.DateTimeField(null=True, blank=True)  # uploaders were told; removal waits WARN_DAYS after this

    @property
    def public_name(self):
        # The stored name belongs to the first importer of this deduplicated file.
        return f"demo-{self.pk}.dem"

    def __str__(self):
        return f"{self.original_name} ({self.sha256[:10]})"


class DemoUpload(models.Model):
    class ReplayDenial(models.TextChoices):
        FULL = "replay_storage_full", "Replay storage limit exceeded"
        UNKNOWN = "replay_storage_unknown", "Replay storage usage is unknown"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="demo_uploads")
    demo = models.ForeignKey(Demo, on_delete=models.CASCADE, related_name="uploads")
    replay_pending = models.BooleanField(default=False, db_default=False)
    replay_denial = models.CharField(max_length=32, blank=True, default="", db_default="", choices=ReplayDenial.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "demo"], name="uniq_user_demo")]


class Match(models.Model):
    class Verification(models.TextChoices):  # spec §8.2
        VERIFIED = "verified", "Verified"
        PARTIAL = "partially_verified", "Partially verified"
        UNVERIFIED = "unverified", "Unverified"

    demo = models.OneToOneField(Demo, on_delete=models.CASCADE, related_name="match")
    map_name = models.CharField(max_length=64)
    tickrate = models.FloatField(default=64)
    rounds_played = models.PositiveSmallIntegerField()
    side_round_wins = models.JSONField(default=dict)
    teams = models.JSONField(default=list)  # [{name, start_side, players, score}]
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    server_name = models.CharField(max_length=255, blank=True)
    # Manual uploads prove file integrity (hash), not origin -> unverified by default.
    verification = models.CharField(max_length=20, choices=Verification.choices, default=Verification.UNVERIFIED)
    rating_formula = models.CharField(max_length=32)
    warnings = models.JSONField(default=list)
    kills = models.JSONField(default=list)  # normalized event stream (move to its own table/ClickHouse on evidence)
    provenance = models.JSONField(default=dict)
    # Integrity (spec §8): a review signal, never proof of wrongdoing. See matches/integrity.py.
    risk_score = models.PositiveSmallIntegerField(default=0)
    risk_flags = models.JSONField(default=list, blank=True)  # [{code, weight, detail}]
    review_status = models.CharField(max_length=10, default="none", db_index=True,
                                     choices=[("none", "Not reviewed"), ("cleared", "Cleared"), ("flagged", "Flagged")])
    played_at = models.DateTimeField(null=True, blank=True)  # when the game was played (from FACEIT), not when imported
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class MatchPositions(models.Model):
    """Sampled player positions of a match (parser `positions`), for the 2D replay and heatmaps. Kept apart from Match
    because it is large (~0.5 MB) and only the replay endpoints need it."""
    match = models.OneToOneField(Match, on_delete=models.CASCADE, related_name="positions")
    data = models.JSONField(default=dict)
    size_bytes = models.PositiveBigIntegerField(null=True, blank=True)


class AuditLog(models.Model):
    """Who did what to which match and why (spec §8: moderation needs an audit trail)."""
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    action = models.CharField(max_length=40)
    match = models.ForeignKey(Match, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit")
    target_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    detail = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class Round(models.Model):
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="rounds")
    number = models.PositiveSmallIntegerField()
    winner = models.CharField(max_length=2, blank=True)
    reason = models.CharField(max_length=32, blank=True)
    start_tick = models.IntegerField()
    end_tick = models.IntegerField()
    t_players = models.JSONField(default=list)
    ct_players = models.JSONField(default=list)

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["match", "number"], name="uniq_match_round")]


class PlayerMatchStat(models.Model):
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="players")
    steamid = models.CharField(max_length=20, db_index=True)
    name = models.CharField(max_length=64)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="match_stats")
    rounds = models.PositiveSmallIntegerField()
    kills = models.PositiveSmallIntegerField()
    deaths = models.PositiveSmallIntegerField()
    assists = models.PositiveSmallIntegerField()
    team_kills = models.PositiveSmallIntegerField(default=0)
    headshot_kills = models.PositiveSmallIntegerField()
    damage = models.PositiveIntegerField()
    utility_damage = models.PositiveIntegerField()
    opening_kills = models.PositiveSmallIntegerField()
    opening_deaths = models.PositiveSmallIntegerField()
    clutch_attempts = models.PositiveSmallIntegerField()
    clutch_wins = models.PositiveSmallIntegerField()
    multi_kills = models.JSONField(default=dict)
    # Derived; null = unavailable (never estimated)
    kd = models.FloatField(null=True)
    adr = models.FloatField(null=True)
    hs_pct = models.FloatField(null=True)
    kast_pct = models.FloatField(null=True)
    entry_success_pct = models.FloatField(null=True)
    rating = models.FloatField(null=True)
    rating_formula = models.CharField(max_length=32)

    class Meta:
        ordering = ["-kills"]
        constraints = [models.UniqueConstraint(fields=["match", "steamid"], name="uniq_match_player")]


class Highlight(models.Model):
    class Feedback(models.TextChoices):
        CORRECT = "correct", "Correct"
        WRONG = "wrong", "Wrong"

    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="highlights")
    type = models.CharField(max_length=20, db_index=True)
    round_number = models.PositiveSmallIntegerField()
    steamid = models.CharField(max_length=20, db_index=True)
    label = models.CharField(max_length=64)
    start_tick = models.IntegerField()
    end_tick = models.IntegerField()
    evidence_ticks = models.JSONField(default=list)
    detector = models.CharField(max_length=32)
    feedback = models.CharField(max_length=10, choices=Feedback.choices, blank=True)  # precision tracking (§5.5)

    class Meta:
        ordering = ["round_number", "start_tick"]


def _clip_path(instance, filename):
    import uuid

    # Unguessable name: clips are served as plain media files (the <video> tag sends no token).
    return f"clips/{instance.match_id}/{uuid.uuid4().hex}.mp4"


class Clip(models.Model):
    """A rendered in-game POV video of one moment or round, produced by a render agent (spec §5.7)."""

    class Kind(models.TextChoices):
        MOMENT = "moment", "Moment"  # the player's highlights in one round, with padding
        ROUND = "round", "Round"  # the whole round from the player's eyes
        MONTAGE = "montage", "Montage"  # several of the player's moments joined into one video

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RENDERING = "rendering", "Rendering"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"

    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="clips")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="clips")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    round_number = models.PositiveSmallIntegerField()  # 0 for montages
    sources = models.JSONField(default=list, blank=True)  # ordered multi-match capture plans; empty for single demos
    rounds = models.JSONField(default=list)  # montage: the rounds it covers, ascending
    segments = models.JSONField(default=list)  # [[start_tick, end_tick], ...] the agent records in order
    steamid = models.CharField(max_length=20)
    player_name = models.CharField(max_length=64)
    options = models.JSONField(default=dict)  # normalized render options, see pricing.py
    options_key = models.CharField(max_length=32, blank=True, db_index=True)
    priority = models.PositiveSmallIntegerField(default=1)  # queue rank, higher first
    credit_cost = models.PositiveSmallIntegerField(default=0)
    refunded = models.BooleanField(default=False)
    start_tick = models.IntegerField()
    end_tick = models.IntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED, db_index=True)
    error = models.TextField(blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    agent = models.CharField(max_length=64, blank=True)
    operator_claim = models.BooleanField(null=True)  # legacy claims have no recorded source
    claimed_at = models.DateTimeField(null=True, blank=True)
    file = models.FileField(upload_to=_clip_path, null=True, blank=True)
    size_bytes = models.BigIntegerField(null=True, blank=True)
    duration_s = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.kind} r{self.round_number} {self.player_name} ({self.status})"


class Appeal(models.Model):
    """A player's request for a human to look again at a match that is flagged or held out of the rankings (spec §8: moderation
    decisions need an audit trail and an appeal path). Only a reviewer decides; the risk score never punishes anyone by itself."""
    class Status(models.TextChoices):
        OPEN = "open"
        ACCEPTED = "accepted"
        REJECTED = "rejected"

    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="appeals")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="appeals")
    message = models.CharField(max_length=1000)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decision_note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["match", "user"], condition=models.Q(status="open"), name="one_open_appeal")]


class CoachDrillCompletion(models.Model):
    """A user's completed practice checklist item."""

    class Drill(models.TextChoices):
        TEAM_FLASH = "team_flash"
        FLASH_WASTE = "flash_waste"
        LOW_UTIL_DAMAGE = "low_util_damage"
        OPENING_LOSSES = "opening_losses"
        EARLY_DEATHS = "early_deaths"
        LOW_KAST = "low_kast"
        TEAM_KILLS = "team_kills"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="coach_drills")
    drill = models.CharField(max_length=24, choices=Drill.choices)
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("user", "drill"), name="uniq_coach_user_drill"),
        ]


class SteamHistoryAccess(models.Model):
    """Owner-only grant bound to the Steam identity verified by Valve."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    steam_id = models.CharField(max_length=20)
    sealed = models.TextField(editable=False)
    verified_at = models.DateTimeField(auto_now=True)
    last_checked_at = models.DateTimeField(null=True, blank=True, db_index=True)
    detected = models.PositiveIntegerField(default=0)
    discovery_status = models.CharField(max_length=24, default="never")


from .reel_models import Reel, ReelLike  # noqa: E402,F401
