from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    """Global account roles (spec §3.3). Team roles live on TeamMembership, not here."""

    # Render credits: a clip costs some (matches/pricing.py); failed renders are refunded.
    credits = models.IntegerField(default=50)
    # Notification kinds the user switched off (spec §5.10: user controls event types).
    notify_off = models.JSONField(default=list, blank=True)
    # Email channel: opt-in, off by default (spec §5.10)
    email_notifications = models.BooleanField(default=False)
    telegram_chat_id = models.BigIntegerField(null=True, blank=True, unique=True)  # set by the bot's /start <code>; accounts/telegram.py
    totp_secret = models.TextField(blank=True, default="")  # encrypted (accounts/totp.py); active only when totp_enabled
    totp_enabled = models.BooleanField(default=False)
    admin_scopes = models.JSONField(default=list, blank=True)  # staff only: which admin-panel areas this person may use (adminpanel/perms.py)
    totp_last_step = models.BigIntegerField(default=0)  # newest accepted time step: a code cannot be replayed
    weekly_digest = models.BooleanField(default=False)  # opt-in Monday summary email; accounts/digest.py
    last_digest_at = models.DateTimeField(null=True, blank=True)
    email_verified = models.BooleanField(default=False)  # the owner proved they control `email` (accounts/emailverify.py)

    class Role(models.TextChoices):
        USER = "user", "User"
        PRO = "pro", "Pro"
        ADMIN = "admin", "Admin"

    class Visibility(models.TextChoices):
        PRIVATE = "private", "Private"
        FRIENDS = "friends", "Friends"
        PUBLIC = "public", "Public"

    email = models.EmailField(unique=True, null=True, blank=True)  # Steam-only accounts have none
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.USER)
    # Filled only via Steam OpenID (identity only — never GC access, never a password).
    steam_id = models.CharField(max_length=20, unique=True, null=True, blank=True)
    # FACEIT Connect identity (OAuth). Nickname is display-only and refreshed on each sign-in.
    faceit_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    faceit_nickname = models.CharField(max_length=64, blank=True, default="")
    show_steam_id = models.BooleanField(default=False)  # §10.2: public only with consent
    language = models.CharField(max_length=5, default="en")
    timezone = models.CharField(max_length=64, default="UTC")
    timezone_auto = models.BooleanField(default=True, db_default=True)
    region = models.CharField(max_length=2, blank=True, default="", db_default="")

    class HourCycle(models.TextChoices):
        AUTO = "auto", "Automatic"
        H12 = "h12", "12-hour"
        H23 = "h23", "24-hour"

    hour_cycle = models.CharField(max_length=4, choices=HourCycle.choices, default=HourCycle.AUTO, db_default="auto")
    # Privacy-first: private by default, granular per surface (§5.9, §10.2)
    profile_visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE)
    match_visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE)
    highlight_visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE)
    stats_visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.PRIVATE)
    # AI training consent: separate, optional, revocable (§5.8)
    ai_training_opt_in = models.BooleanField(default=False)


class Team(models.Model):
    name = models.CharField(max_length=64)
    tag = models.CharField(max_length=8, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class TeamMembership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Team Owner"
        MEMBER = "member", "Team Member"
        COACH = "coach", "Coach"

    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="team_memberships")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)
    joined_at = models.DateTimeField(auto_now_add=True)
    # New members can separately grant and revoke team access to their stats (§10.2).
    share_stats = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["team", "user"], name="uniq_team_member")]


NOTIFICATION_KINDS = ("analysis_done", "highlight", "video_ready", "video_failed", "team_invite", "friend_request", "demo_expiring", "tournament_start", "tournament_end", "appeal_accepted", "appeal_rejected", "pro_ended", "ticket_reply", "new_login")
KEEP_PER_USER = 200


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=24)
    data = models.JSONField(default=dict, blank=True)  # parameters for the text, e.g. {"map": "de_mirage"}
    url = models.CharField(max_length=200, blank=True)  # in-app path, never an external link
    dedupe_key = models.CharField(max_length=80, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["user", "dedupe_key"], condition=~models.Q(dedupe_key=""),
                                               name="uniq_notification_key")]


class Device(models.Model):
    """A desktop agent the user authorised (spec §4.2). Tokens are stored hashed; the access token is short-lived and the
    refresh token rotates on every use. Presenting an already-used refresh token revokes the device (theft signal)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="devices")
    name = models.CharField(max_length=64)
    os = models.CharField(max_length=32, blank=True)
    version = models.CharField(max_length=32, blank=True)
    access_hash = models.CharField(max_length=64, unique=True)
    access_expires = models.DateTimeField()
    refresh_hash = models.CharField(max_length=64, unique=True)
    prev_refresh_hash = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(null=True, blank=True)
    health = models.JSONField(default=dict, blank=True)  # last heartbeat: cpu/ram/gpu, state
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class DeviceCode(models.Model):
    """Pending device authorisation (RFC 8628): the agent shows `user_code`; the user approves it while signed in."""
    device_code_hash = models.CharField(max_length=64, unique=True)
    user_code = models.CharField(max_length=9, unique=True)
    name = models.CharField(max_length=64)
    os = models.CharField(max_length=32, blank=True)
    version = models.CharField(max_length=32, blank=True)
    expires_at = models.DateTimeField()
    last_polled_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    redeemed = models.BooleanField(default=False)


class TeamInvite(models.Model):
    """An owner's invitation for a user to join a team in a given role (spec §3.3, §5.9). The invited user decides."""
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="invites")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="team_invites")
    role = models.CharField(max_length=10, choices=TeamMembership.Role.choices, default=TeamMembership.Role.MEMBER)
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["team", "user"], name="uniq_team_invite")]


class Friendship(models.Model):
    """A friend request that becomes a friendship when the addressee accepts. One row per pair: if B requests A while A's
    request to B is pending, the view accepts that row instead of creating a second one."""
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="friend_requests_sent")
    addressee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="friend_requests_received")
    accepted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["requester", "addressee"], name="uniq_friend_direction"),
            models.CheckConstraint(condition=~models.Q(requester=models.F("addressee")), name="friend_not_self"),
        ]


class UserBlock(models.Model):
    """A block owned by one user. Its visibility restrictions apply to both directions."""
    blocker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocks_sent")
    blocked = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocks_received")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["blocker", "blocked"], name="uniq_user_block"),
            models.CheckConstraint(condition=~models.Q(blocker=models.F("blocked")), name="user_block_not_self"),
        ]


API_SCOPES = ("profile:read", "matches:read", "stats:read")


class ApiKey(models.Model):
    """A scoped, read-only credential for the public developer API (spec §5.12). Only the SHA-256 of the secret is stored; the
    secret itself is shown once at creation. `prefix` (first characters) lets the owner recognise a key in the list."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="api_keys")
    name = models.CharField(max_length=60)
    prefix = models.CharField(max_length=12)
    key_hash = models.CharField(max_length=64, unique=True)
    scopes = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    use_count = models.PositiveIntegerField(default=0)
    revoked_at = models.DateTimeField(null=True, blank=True)


class ApiKeyUsage(models.Model):
    """Daily request counters per key, endpoint and status code (spec §5.12 usage analytics). Counters only: no request
    bodies, no IP addresses. Rows older than 90 days are pruned when the owner opens the usage view."""
    key = models.ForeignKey(ApiKey, on_delete=models.CASCADE, related_name="usage")
    day = models.DateField()
    endpoint = models.CharField(max_length=60)
    status = models.PositiveSmallIntegerField()
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["key", "day", "endpoint", "status"], name="uniq_key_usage")]
        indexes = [models.Index(fields=["key", "day"])]


class OAuthApp(models.Model):
    """A third-party application registered by a developer (spec §5.12). `secret_hash` is empty for public clients."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="oauth_apps")
    name = models.CharField(max_length=60)
    client_id = models.CharField(max_length=40, unique=True)
    secret_hash = models.CharField(max_length=64, blank=True)
    redirect_uris = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    disabled = models.BooleanField(default=False, db_default=False)

    def invalidate_authorizations(self):
        """Remove pending codes and issued grants while the caller holds the app row lock."""
        OAuthCode.objects.filter(app=self).delete()
        self.grants.all().delete()


class OAuthGrant(models.Model):
    """One authorisation a person gave an app: the current access and refresh token (hashes only)."""
    app = models.ForeignKey(OAuthApp, on_delete=models.CASCADE, related_name="grants")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="oauth_grants")
    scopes = models.JSONField(default=list)
    access_hash = models.CharField(max_length=64, db_index=True)
    access_expires_at = models.DateTimeField()
    refresh_hash = models.CharField(max_length=64, db_index=True)
    previous_refresh_hash = models.CharField(max_length=64, blank=True, db_index=True)
    refresh_expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)


class OAuthCode(models.Model):
    """A one-time authorisation code. Kept after use so that a second use can be noticed."""
    app = models.ForeignKey(OAuthApp, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    code_hash = models.CharField(max_length=64, unique=True)
    redirect_uri = models.CharField(max_length=300)
    scopes = models.JSONField(default=list)
    challenge = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    grant = models.ForeignKey(OAuthGrant, null=True, blank=True, on_delete=models.SET_NULL)


WEBHOOK_EVENTS = ("match.analyzed", "highlight.found", "clip.ready", "ping")
WEBHOOK_MAX_FAILURES = 10  # consecutive failures before a hook is switched off


class Webhook(models.Model):
    """Outgoing, signed event delivery to a URL the owner controls (spec §5.12). The secret is shown once at creation."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="webhooks")
    url = models.URLField(max_length=300)
    secret = models.CharField(max_length=64)
    events = models.JSONField(default=list)
    active = models.BooleanField(default=True)
    consecutive_failures = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class WebhookDelivery(models.Model):
    webhook = models.ForeignKey(Webhook, on_delete=models.CASCADE, related_name="deliveries")
    event = models.CharField(max_length=24)
    event_id = models.CharField(max_length=120)  # idempotency: one delivery per hook per event
    payload = models.JSONField(default=dict)
    ok = models.BooleanField(default=False)
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    error = models.CharField(max_length=200, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["webhook", "event_id"], name="uniq_webhook_event")]
        ordering = ["-created_at"]


class PushSubscription(models.Model):
    """A browser/device that agreed to receive Web Push notifications (spec §5.10). The endpoint is the push service's URL for this
    browser; p256dh/auth are the keys the message is encrypted to. Created only by the signed-in owner; removed on unsubscribe,
    on 404/410 from the push service, or after repeated failures."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_subscriptions")
    endpoint = models.URLField(max_length=600, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    user_agent = models.CharField(max_length=200, blank=True)
    failures = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    last_ok_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class TelegramLinkCode(models.Model):
    """One-time code in a t.me deep link that connects a Telegram chat to an account. Valid 15 minutes, used once."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="telegram_codes")
    code = models.CharField(max_length=40, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)


class RecoveryCode(models.Model):
    """One-time codes for when the authenticator phone is lost. Only the SHA-256 is stored."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="recovery_codes")
    code_hash = models.CharField(max_length=64, db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)


class EmailSetupChallenge(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    email = models.EmailField()
    session_key = models.CharField(max_length=64)
    code_hash = models.CharField(max_length=64)
    sent_at = models.DateTimeField()
    window_started_at = models.DateTimeField()
    send_count = models.PositiveSmallIntegerField()
    failed_attempts = models.PositiveSmallIntegerField(default=0)
    confirmed = models.BooleanField(default=False)


class LoginSession(models.Model):
    """One signed-in browser/device. Its token is random and stored only as a SHA-256 (accounts/sessions.py)."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="login_sessions")
    key_hash = models.CharField(max_length=64, unique=True)
    user_agent = models.CharField(max_length=300, blank=True)
    ip = models.CharField(max_length=45, null=True, blank=True)
    country_code = models.CharField(max_length=2, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField()


class MobilePushSubscription(models.Model):
    """One opt-in Expo installation bound to one sign-in session."""

    session = models.OneToOneField(
        LoginSession, on_delete=models.CASCADE, related_name="mobile_push_subscription",
    )
    token = models.CharField(max_length=200, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)


class KnownDevice(models.Model):
    """Browser+OS combinations this account has signed in from: the basis of the new-device alert."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="known_devices")
    fingerprint = models.CharField(max_length=32)
    label = models.CharField(max_length=80)
    first_seen = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "fingerprint"], name="one_known_device")]


class OAuthIdentity(models.Model):
    """A Google or Discord account linked to a DemoLens account (accounts/oauth.py). Steam and FACEIT keep their own columns."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="oauth_identities")
    provider = models.CharField(max_length=12)
    subject = models.CharField(max_length=64)  # the provider's stable account id
    display = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["provider", "subject"], name="one_identity_per_provider_account"),
            models.UniqueConstraint(fields=["user", "provider"], name="one_identity_per_provider_per_user"),
        ]


class PendingFileDeletion(models.Model):
    """Durable work item. No foreign key to the account that just disappeared."""
    name = models.CharField(max_length=1024, unique=True)
    attempts = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    next_try = models.DateTimeField(default=timezone.now, db_index=True)


class LocalSummary(models.Model):
    """Private, unverified counters supplied by an authorized desktop device."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="local_summaries")
    schema_version = models.CharField(max_length=1)
    sha256 = models.CharField(max_length=64)
    file_size = models.PositiveBigIntegerField()
    parser_version = models.CharField(max_length=32)
    rounds = models.PositiveBigIntegerField()
    highlights = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("owner", "sha256", "parser_version"), name="local_summary_owner_digest_parser"),
        ]
