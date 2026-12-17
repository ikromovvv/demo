from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.contrib.auth import password_validation
from rest_framework import serializers

from .models import User

# ISO 3166-1 alpha-2 country and territory codes.
REGIONS = frozenset("""
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ
BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ
CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ
DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR
GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY
HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP
KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY
MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ
NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY
QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ
TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ
VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW
""".split())


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)
    email = serializers.EmailField()  # required for password accounts

    class Meta:
        model = User
        fields = ["username", "email", "password"]

    def validate_email(self, v):
        if User.objects.filter(email__iexact=v).exists():
            raise serializers.ValidationError("user with this email already exists.")
        return v.lower()

    def validate(self, attrs):
        password_validation.validate_password(attrs["password"], User(username=attrs["username"], email=attrs["email"]))
        return attrs

    def create(self, data):
        return User.objects.create_user(**data)


class MeSerializer(serializers.ModelSerializer):
    region = serializers.CharField(max_length=2, allow_blank=True, required=False)
    has_password = serializers.SerializerMethodField()
    oauth = serializers.SerializerMethodField()  # linked Google/Discord accounts: {provider: display name}
    admin_scopes = serializers.SerializerMethodField()  # the effective admin-panel areas (superuser: all)

    def get_oauth(self, obj):
        return {i.provider: i.display for i in obj.oauth_identities.all()}

    def get_admin_scopes(self, obj):
        from adminpanel.perms import scopes_of
        return scopes_of(obj)

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "role", "steam_id", "show_steam_id", "language", "timezone",
            "timezone_auto", "region", "hour_cycle",
            "profile_visibility", "match_visibility", "highlight_visibility", "stats_visibility",
            "ai_training_opt_in", "email_notifications", "weekly_digest", "totp_enabled", "email_verified", "is_staff", "admin_scopes", "oauth", "has_password", "faceit_id", "faceit_nickname", "credits",
        ]
        read_only_fields = ["id", "role", "steam_id", "email", "faceit_id", "faceit_nickname", "credits", "email_verified", "is_staff", "totp_enabled"]

    def validate_timezone(self, value):
        try:
            if value in {"localtime", "posixrules"} or value.startswith(("posix/", "right/")):
                raise ValueError("System-specific time zone")
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise serializers.ValidationError("Enter a valid IANA time zone.") from None
        return value

    def validate_region(self, value):
        if value and (not value.isascii() or value.upper() not in REGIONS):
            raise serializers.ValidationError("Enter a valid two-letter region code.")
        return value.upper()

    def validate(self, attrs):
        if attrs.get("timezone_auto"):
            # Device time zones are used for display. The server schedules digests in UTC in auto mode.
            attrs["timezone"] = "UTC"
        elif "timezone" in attrs:
            attrs["timezone_auto"] = False
        return attrs

    def update(self, instance, validated_data):
        # A profile PATCH must not rewrite fields changed by another session or the billing worker.
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if validated_data:
            instance.save(update_fields=validated_data.keys())
        instance.refresh_from_db()
        return instance

    def validate_weekly_digest(self, v):
        return self.validate_email_notifications(v)

    def validate_email_notifications(self, v):
        if v and not (self.instance and self.instance.email_verified):
            raise serializers.ValidationError("Verify your email address first.")
        return v

    def get_has_password(self, obj):
        return obj.has_usable_password()
