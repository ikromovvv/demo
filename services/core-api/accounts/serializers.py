from django.contrib.auth import password_validation
from rest_framework import serializers

from .models import User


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
            "profile_visibility", "match_visibility", "highlight_visibility", "stats_visibility",
            "ai_training_opt_in", "email_notifications", "weekly_digest", "totp_enabled", "email_verified", "is_staff", "admin_scopes", "oauth", "has_password", "faceit_id", "faceit_nickname", "credits",
        ]
        read_only_fields = ["id", "role", "steam_id", "email", "faceit_id", "faceit_nickname", "credits", "email_verified", "is_staff", "totp_enabled"]

    def validate_weekly_digest(self, v):
        return self.validate_email_notifications(v)

    def validate_email_notifications(self, v):
        if v and not (self.instance and self.instance.email_verified):
            raise serializers.ValidationError("Verify your email address first.")
        return v

    def get_has_password(self, obj):
        return obj.has_usable_password()
